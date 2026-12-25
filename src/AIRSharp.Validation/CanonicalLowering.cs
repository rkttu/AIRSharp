using System.Collections.Immutable;
using System.Numerics;

namespace AIRSharp;

// This form is for code generation only. The original validated AIR carries the public
// diagnostics, approval, canonical JSON, and reference interpreter contract.
public static class CanonicalLowering
{
    private const string Synthetic = "decision";
    private const int MaxSplitAttempts = 128;
    private const int MaxBooleanInputs = 4;
    private const int MaxProofSteps = 100_000;

    public static ImmutableArray<AirFunction> Lower(ApprovedModule approved)
    {
        var functions = approved.Validated.Module.Functions;
        var lowered = functions.Select(function =>
        {
            try
            {
                var reducer = new Reducer(function.Signature);
                var body = reducer.Lower(function.Body);
                if (ReferenceEquals(body, function.Body) ||
                    Count(body) > AirFormat.MaxFunctionNodes || Depth(body) > AirFormat.MaxExpressionDepth)
                    return function;

                int index = 0;
                return function with { Body = Relabel(body, ref index) };
            }
            catch (ProofLimit)
            {
                return function;
            }
        }).ToImmutableArray();
        return lowered.Sum(function => Count(function.Body)) <= AirFormat.MaxModuleNodes ? lowered : functions;
    }

    private static IEnumerable<Expression> Children(Expression expression) => expression switch
    {
        Binary binary => [binary.Left, binary.Right],
        Conditional branch => [branch.Condition, branch.Then, branch.Else],
        Call call => call.Arguments,
        ExternalCall call => call.Arguments,
        _ => []
    };

    private static int Count(Expression expression) => 1 + Children(expression).Sum(Count);
    private static int Depth(Expression expression) => 1 + Children(expression).Select(Depth).DefaultIfEmpty().Max();

    private static Expression Relabel(Expression expression, ref int index)
    {
        string id = FormattableString.Invariant($"lowered_{++index}");
        switch (expression)
        {
            case Binary binary:
                return new Binary(id, binary.Operator, Relabel(binary.Left, ref index), Relabel(binary.Right, ref index));
            case Conditional branch:
                return new Conditional(id, Relabel(branch.Condition, ref index), Relabel(branch.Then, ref index),
                    Relabel(branch.Else, ref index));
            case Call call:
                return new Call(id, call.FunctionId, RelabelArguments(call.Arguments, ref index));
            case ExternalCall call:
                return new ExternalCall(id, call.Reference, call.Api, RelabelArguments(call.Arguments, ref index));
            default:
                return expression with { Id = id };
        }
    }

    private static ImmutableArray<Expression> RelabelArguments(ImmutableArray<Expression> arguments, ref int index)
    {
        var builder = ImmutableArray.CreateBuilder<Expression>(arguments.Length);
        foreach (var argument in arguments)
            builder.Add(Relabel(argument, ref index));
        return builder.MoveToImmutable();
    }

    private static bool ConstantArms(Expression expression) => expression switch
    {
        Constant => true,
        Conditional branch => ConstantArms(branch.Then) && ConstantArms(branch.Else),
        _ => false
    };

    private sealed class ProofLimit : Exception;
    private sealed class UnsupportedPath : Exception;
    private sealed class SplitAt(int point) : Exception
    {
        public int Point { get; } = point;
    }

    private readonly record struct Interval(int First, int Last);
    private readonly record struct Affine(AirType Type, BigInteger Slope, BigInteger Offset)
    {
        public static Affine Bool(bool value) => new(AirType.Bool, 0, value ? 1 : 0);
        public static Affine Int(int value) => new(AirType.I32, 0, value);
        public BigInteger At(int point) => Slope * point + Offset;
    }

    private readonly record struct Piece(Interval Interval, Affine Value);

    private sealed class Reducer(Signature signature)
    {
        private readonly Dictionary<string, bool> booleanValues = new(StringComparer.Ordinal);
        private int steps;

        public Expression Lower(Expression expression)
        {
            var decisions = Decisions(expression);
            return decisions is Conditional ? TryReduce(decisions) ?? decisions : decisions;
        }

        private Expression Decisions(Expression expression)
        {
            if (expression is Conditional && ConstantArms(expression))
                return TryReduce(expression) ?? expression;

            if (expression is Binary binary)
            {
                var left = Decisions(binary.Left);
                var right = Decisions(binary.Right);
                return ReferenceEquals(left, binary.Left) && ReferenceEquals(right, binary.Right)
                    ? binary : binary with { Left = left, Right = right };
            }
            if (expression is Conditional branch)
            {
                var condition = Decisions(branch.Condition);
                var yes = Decisions(branch.Then);
                var no = Decisions(branch.Else);
                return ReferenceEquals(condition, branch.Condition) && ReferenceEquals(yes, branch.Then) &&
                       ReferenceEquals(no, branch.Else) ? branch : branch with { Condition = condition, Then = yes, Else = no };
            }
            return expression;
        }

        private Expression? TryReduce(Expression expression)
        {
            var inputs = new HashSet<string>(StringComparer.Ordinal);
            if (!CollectInputs(expression, inputs))
                return null;

            var used = signature.Parameters.Where(parameter => inputs.Contains(parameter.Id)).ToArray();
            var integers = used.Where(parameter => parameter.Type == AirType.I32).ToArray();
            var booleans = used.Where(parameter => parameter.Type == AirType.Bool).ToArray();
            if (integers.Length > 1 || booleans.Length > MaxBooleanInputs)
                return null;

            try
            {
                int attempts = 0;
                var integer = integers.SingleOrDefault();
                return Decide(0);

                Expression Decide(int index)
                {
                    if (index == booleans.Length)
                    {
                        var pieces = new List<Piece>();
                        Partition(new(int.MinValue, int.MaxValue), expression, pieces, ref attempts);
                        return MakeIntervals(integer, pieces, 0, pieces.Count - 1);
                    }

                    var parameter = booleans[index];
                    booleanValues[parameter.Id] = false;
                    var whenFalse = Decide(index + 1);
                    booleanValues[parameter.Id] = true;
                    var whenTrue = Decide(index + 1);
                    booleanValues.Remove(parameter.Id);
                    return whenTrue == whenFalse ? whenTrue
                        : new Conditional(Synthetic, new Argument(Synthetic, parameter.Id), whenTrue, whenFalse);
                }
            }
            catch (UnsupportedPath)
            {
                return null;
            }
            finally
            {
                booleanValues.Clear();
            }
        }

        private static bool CollectInputs(Expression expression, HashSet<string> inputs)
        {
            if (expression is Call or ExternalCall)
                return false;
            if (expression is Argument argument)
                inputs.Add(argument.ParameterId);
            return Children(expression).All(child => CollectInputs(child, inputs));
        }

        private void Partition(Interval interval, Expression expression, List<Piece> pieces, ref int attempts)
        {
            if (++attempts > MaxSplitAttempts)
                throw new UnsupportedPath();

            Affine result;
            try
            {
                result = Evaluate(expression, interval);
            }
            catch (SplitAt split)
            {
                Partition(new(interval.First, split.Point - 1), expression, pieces, ref attempts);
                Partition(new(split.Point, interval.Last), expression, pieces, ref attempts);
                return;
            }

            if (pieces.Count > 0 && pieces[^1].Value == result)
                pieces[^1] = new(new(pieces[^1].Interval.First, interval.Last), result);
            else
                pieces.Add(new(interval, result));
        }

        private Affine Evaluate(Expression expression, Interval interval)
        {
            if (++steps > MaxProofSteps)
                throw new ProofLimit();

            switch (expression)
            {
                case Constant constant:
                    return constant.Value.Type == AirType.Bool ? Affine.Bool(constant.Value.Boolean)
                        : Affine.Int(constant.Value.Integer);
                case Argument argument:
                    return booleanValues.TryGetValue(argument.ParameterId, out bool value)
                        ? Affine.Bool(value) : new(AirType.I32, 1, 0);
                case Conditional branch:
                    var condition = Evaluate(branch.Condition, interval);
                    return Evaluate(condition.Offset != 0 ? branch.Then : branch.Else, interval);
                case Binary binary:
                    var left = Evaluate(binary.Left, interval);
                    var right = Evaluate(binary.Right, interval);
                    return EvaluateBinary(binary.Operator, left, right, interval);
                default:
                    throw new UnsupportedPath();
            }
        }

        private static Affine EvaluateBinary(BinaryOperator op, Affine left, Affine right, Interval interval)
        {
            var difference = new Affine(AirType.I32, left.Slope - right.Slope, left.Offset - right.Offset);
            if (op is BinaryOperator.Eq or BinaryOperator.Le or BinaryOperator.Lt)
                return Affine.Bool(Compare(op, difference, interval));

            var result = op switch
            {
                BinaryOperator.Sub => difference,
                BinaryOperator.Add => new Affine(AirType.I32, left.Slope + right.Slope, left.Offset + right.Offset),
                BinaryOperator.Mul when left.Slope.IsZero => new(AirType.I32, right.Slope * left.Offset, right.Offset * left.Offset),
                BinaryOperator.Mul when right.Slope.IsZero => new(AirType.I32, left.Slope * right.Offset, left.Offset * right.Offset),
                _ => throw new UnsupportedPath()
            };
            if (!InI32(result.At(interval.First)) || !InI32(result.At(interval.Last)))
                throw new UnsupportedPath();
            return result;
        }

        private static bool InI32(BigInteger value) => value >= int.MinValue && value <= int.MaxValue;

        private static bool Compare(BinaryOperator op, Affine difference, Interval interval)
        {
            if (op == BinaryOperator.Eq)
            {
                if (difference.Slope.IsZero)
                    return difference.Offset.IsZero;

                var solution = BigInteger.DivRem(-difference.Offset, difference.Slope, out var remainder);
                if (!remainder.IsZero || solution < interval.First || solution > interval.Last)
                    return false;
                int point = (int)solution;
                if (point > interval.First)
                    throw new SplitAt(point);
                if (point < interval.Last)
                    throw new SplitAt(point + 1);
                return true;
            }

            bool IsTrue(int x) => op == BinaryOperator.Lt ? difference.At(x) < 0 : difference.At(x) <= 0;
            bool first = IsTrue(interval.First);
            if (first == IsTrue(interval.Last))
                return first;

            long low = interval.First;
            long high = interval.Last;
            // An affine inequality changes truth at most once on a signed integer interval.
            while (high - low > 1)
            {
                long middle = low + (high - low) / 2;
                if (IsTrue((int)middle) == first)
                    low = middle;
                else
                    high = middle;
            }
            throw new SplitAt((int)high);
        }

        private static Expression MakeIntervals(Parameter? integer, List<Piece> pieces, int start, int end)
        {
            if (start == end)
            {
                var value = pieces[start].Value;
                if (value.Type == AirType.Bool)
                    return new Constant(Synthetic, AirValue.From(!value.Offset.IsZero));
                if (value.Slope.IsZero)
                    return new Constant(Synthetic, AirValue.From((int)value.Offset));
                if (!value.Slope.IsOne || !InI32(value.Offset))
                    throw new UnsupportedPath();

                var argument = new Argument(Synthetic, integer!.Id);
                return value.Offset.IsZero ? argument : new Binary(Synthetic, BinaryOperator.Add, argument,
                    new Constant(Synthetic, AirValue.From((int)value.Offset)));
            }

            int pivot = start + (end - start) / 2;
            return new Conditional(Synthetic,
                new Binary(Synthetic, BinaryOperator.Lt, new Argument(Synthetic, integer!.Id),
                    new Constant(Synthetic, AirValue.From(pieces[pivot + 1].Interval.First))),
                MakeIntervals(integer, pieces, start, pivot), MakeIntervals(integer, pieces, pivot + 1, end));
        }
    }
}
