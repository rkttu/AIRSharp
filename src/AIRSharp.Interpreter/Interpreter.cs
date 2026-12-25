using System.Collections.Immutable;

namespace AIRSharp;

public sealed record EvaluationResult(AirValue? Value, string? Failure);

public static class Interpreter
{
    public static EvaluationResult Run(ValidatedModule module, string functionId, ImmutableArray<AirValue> arguments,
        Func<ExternalMethod, ImmutableArray<AirValue>, AirValue>? invokeExternal = null)
    {
        var evaluation = new Evaluation(module, invokeExternal);
        try
        {
            return new(evaluation.Invoke(functionId, arguments), null);
        }
        catch (OverflowException)
        {
            return new(null, "overflow");
        }
    }

    private sealed class Evaluation(ValidatedModule module,
        Func<ExternalMethod, ImmutableArray<AirValue>, AirValue>? invokeExternal)
    {
        private int remaining = AirFormat.EvaluationBudget;

        private void Spend()
        {
            if (--remaining < 0)
                throw new AirException("AIR5002", "Reference evaluation budget exhausted.");
        }

        public AirValue Invoke(string id, ImmutableArray<AirValue> arguments)
        {
            Spend();
            if (!module.Functions.TryGetValue(id, out var function))
                throw new AirException("AIR5002", "Unknown reference evaluator function.");
            var parameters = function.Signature.Parameters;
            if (parameters.Length != arguments.Length)
                throw new AirException("AIR5002", "Invalid reference evaluator arity.");

            var values = new Dictionary<string, AirValue>(parameters.Length, StringComparer.Ordinal);
            for (int index = 0; index < parameters.Length; index++)
            {
                var value = arguments[index];
                if (value.Type != parameters[index].Type)
                    throw new AirException("AIR5002", "Invalid reference evaluator argument type.");
                values.Add(parameters[index].Id, value);
            }
            return Evaluate(function.Body, values);
        }

        private AirValue Evaluate(Expression expression, Dictionary<string, AirValue> frame)
        {
            Spend();
            switch (expression)
            {
                case Constant constant:
                    return constant.Value;
                case Argument argument:
                    return frame[argument.ParameterId];
                case Binary binary:
                    var left = Evaluate(binary.Left, frame);
                    var right = Evaluate(binary.Right, frame);
                    return binary.Operator switch
                    {
                        BinaryOperator.Add => AirValue.From(checked(left.Integer + right.Integer)),
                        BinaryOperator.Sub => AirValue.From(checked(left.Integer - right.Integer)),
                        BinaryOperator.Mul => AirValue.From(checked(left.Integer * right.Integer)),
                        BinaryOperator.Eq => AirValue.From(left == right),
                        BinaryOperator.Lt => AirValue.From(left.Integer < right.Integer),
                        BinaryOperator.Le => AirValue.From(left.Integer <= right.Integer),
                        _ => throw new InvalidOperationException("Unknown AIR operator.")
                    };
                case Conditional conditional:
                    return Evaluate(Evaluate(conditional.Condition, frame).Boolean ? conditional.Then : conditional.Else, frame);
                case Call call:
                    var args = ImmutableArray.CreateBuilder<AirValue>(call.Arguments.Length);
                    foreach (var argument in call.Arguments)
                        args.Add(Evaluate(argument, frame));
                    return Invoke(call.FunctionId, args.MoveToImmutable());
                case ExternalCall call:
                    if (invokeExternal is null)
                        throw new AirException("AIR5002", "The reference evaluator requires an isolated external adapter.");
                    var operands = ImmutableArray.CreateBuilder<AirValue>(call.Arguments.Length);
                    foreach (var argument in call.Arguments)
                        operands.Add(Evaluate(argument, frame));
                    return invokeExternal(module.ExternalMethods[(call.Reference, call.Api)], operands.MoveToImmutable());
                default:
                    throw new InvalidOperationException("Unknown AIR expression.");
            }
        }
    }
}
