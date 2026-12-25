using System.Collections.Immutable;
using Xunit;

namespace AIRSharp.Tests;

public sealed class CanonicalLoweringTests
{
    private const string Entry = "entry";
    private int nextId;

    [Fact]
    public void CanonicalizesSignedComplementAndGuardedCheckedBranches()
    {
        // x+1 is reached only below zero. The other arm evaluates a different expression.
        var first = Program(If(Binary(BinaryOperator.Lt, Arg("x"), Int(0)),
            Binary(BinaryOperator.Add, Arg("x"), Int(1)), Int(7)), true, new Parameter("x", AirType.I32));
        var second = Program(If(Binary(BinaryOperator.Le, Int(0), Arg("x")),
            Int(7), Binary(BinaryOperator.Sub, Arg("x"), Int(-1))), true, new Parameter("x", AirType.I32));

        var a = Lower(first);
        var b = Lower(second);
        Assert.Equal(CanonicalJson.Module(a.Validated.Module), CanonicalJson.Module(b.Validated.Module));
        CheckIdempotence(a);
        foreach (int input in new[] { int.MinValue, -1, 0, 1, int.MaxValue })
        {
            Check(true, input < 0 ? input + 1 : 7, first, a, AirValue.From(input));
            Check(true, input < 0 ? input + 1 : 7, second, b, AirValue.From(input));
        }
    }

    [Fact]
    public void IsolatesAnEqualityPointAndJoinsRedundantSignedIntervals()
    {
        var negative = If(Binary(BinaryOperator.Le, Arg("x"), Int(-1)), Int(7), Int(4));
        var first = Program(If(Binary(BinaryOperator.Eq, Arg("x"), Int(0)), Int(7), negative), false,
            new Parameter("x", AirType.I32));
        var second = Program(If(Binary(BinaryOperator.Lt, Int(0), Arg("x")), Int(4), Int(7)), false,
            new Parameter("x", AirType.I32));
        var a = Lower(first);
        Assert.Equal(CanonicalJson.Module(a.Validated.Module), CanonicalJson.Module(Lower(second).Validated.Module));
        CheckIdempotence(a);
        foreach (int input in new[] { int.MinValue, -1, 0, 1, int.MaxValue })
            Check(true, input <= 0 ? 7 : 4, first, a, AirValue.From(input));
    }

    [Fact]
    public void PreservesCheckedIntermediateAndShortCircuitInPotentiallyFailingConditions()
    {
        var sum = Binary(BinaryOperator.Add, Arg("x"), Int(1));
        var cancellation = Binary(BinaryOperator.Sub, sum, Int(1));
        var predicate = Binary(BinaryOperator.Eq, cancellation, Arg("x"));
        var guarded = If(Arg("chosen"), predicate, Flag(false));
        var original = Program(If(guarded, Int(9), Int(9)), true, new Parameter("x", AirType.I32), new("chosen", AirType.Bool));
        var lowered = Lower(original);
        Assert.Same(original.Validated.Module.Functions[0].Body, lowered.Validated.Module.Functions[0].Body);
        Check(false, 0, original, lowered, AirValue.From(int.MaxValue), AirValue.From(true));
        Check(true, 9, original, lowered, AirValue.From(int.MaxValue), AirValue.From(false));
        Check(true, 9, original, lowered, AirValue.From(int.MinValue), AirValue.From(true));
    }

    [Fact]
    public void RetainsCallOrderAndDoesNotHoistAnUnselectedCall()
    {
        var signature = new Signature(Entry, "Entry", [new("chosen", AirType.Bool)], AirType.I32);
        var left = new ExternalCall(Id(), "library", "left", []);
        var right = new ExternalCall(Id(), "library", "right", []);
        var body = If(Arg("chosen"), If(Binary(BinaryOperator.Lt, left, right), Int(9), Int(9)), Int(7));
        var module = new AirModule("normalization", [new(signature, true, body)]) { References = ["library"] };
        var methods = ImmutableDictionary.Create<(string, string), ExternalMethod>()
            .Add(("library", "left"), new("Fixture", "Fixture.Methods", "Left", [], AirType.I32, true))
            .Add(("library", "right"), new("Fixture", "Fixture.Methods", "Right", [], AirType.I32, false));
        var approved = Validator.Approve(Validator.Validate(module, methods), new("normalization", [new(signature, true)]));
        var lowered = Lower(approved);
        Assert.Same(body, lowered.Validated.Module.Functions[0].Body);
        foreach (var version in new[] { approved, lowered })
        {
            var calls = new List<string>();
            AirValue Invoke(ExternalMethod target, ImmutableArray<AirValue> _)
            {
                calls.Add(target.Member);
                if (target.Member == "Left")
                    throw new OverflowException();
                return AirValue.From(1);
            }

            var skipped = Interpreter.Run(version.Validated, Entry, [AirValue.From(false)], Invoke);
            Assert.Equal(AirValue.From(7), skipped.Value);
            Assert.Empty(calls);
            var failed = Interpreter.Run(version.Validated, Entry, [AirValue.From(true)], Invoke);
            Assert.Equal("overflow", failed.Failure);
            Assert.Equal(["Left"], calls);
        }
    }

    [Fact]
    public void KeepsUnsupportedNonlinearAndMultipleIntegerProofs()
    {
        var product = Binary(BinaryOperator.Mul, Arg("x"), Arg("x"));
        var first = Program(If(Binary(BinaryOperator.Lt, Arg("x"), Int(10)), product, Int(3)), true,
            new Parameter("x", AirType.I32));
        var second = Program(If(Binary(BinaryOperator.Eq, Arg("x"), Arg("y")), Int(1), Int(2)), false,
            new Parameter("x", AirType.I32), new("y", AirType.I32));
        Assert.Same(first.Validated.Module.Functions[0].Body, Lower(first).Validated.Module.Functions[0].Body);
        Assert.Same(second.Validated.Module.Functions[0].Body, Lower(second).Validated.Module.Functions[0].Body);
        Check(false, 0, first, Lower(first), AirValue.From(int.MinValue));
        Check(true, 2, second, Lower(second), AirValue.From(int.MinValue), AirValue.From(int.MaxValue));
    }

    [Fact]
    public void LeavesInternalCallsInPlace()
    {
        var signature = new Signature(Entry, "Entry", [.. Enumerable.Range(1, 5).Select(i => new Parameter($"b{i}", AirType.Bool))],
            AirType.I32);
        var target = new Signature("target", "Target", [], AirType.Bool);
        Expression predicate = new Call(Id(), "target", []);
        foreach (var parameter in signature.Parameters)
            predicate = If(Arg(parameter.Id), predicate, Flag(false));
        var body = If(predicate, Int(1), Int(0));
        var module = new AirModule("normalization", [new(signature, false, body), new(target, false, Flag(true))]);
        var approved = Validator.Approve(Validator.Validate(module), new("normalization", [new(signature, false), new(target, false)]));
        Assert.Same(body, Lower(approved).Validated.Module.Functions[0].Body);
    }

    [Fact]
    public void RetainsTheOriginalWhenTheIntervalProofExceedsItsBound()
    {
        Expression Build(int first, int last)
        {
            if (first == last)
                return Int(first % 2);
            int middle = (first + last) / 2;
            return If(Binary(BinaryOperator.Lt, Arg("x"), Int(middle + 1)),
                Build(first, middle), Build(middle + 1, last));
        }

        var body = Build(1, 80);
        var original = Program(body, false, new Parameter("x", AirType.I32));
        var lowered = Lower(original);
        Assert.Same(body, lowered.Validated.Module.Functions[0].Body);
        Check(true, 1, original, lowered, AirValue.From(int.MinValue));
        Check(true, 0, original, lowered, AirValue.From(int.MaxValue));
    }

    private ApprovedModule Program(Expression expression, bool overflow, params Parameter[] parameters)
    {
        var signature = new Signature(Entry, "Entry", [.. parameters], AirType.I32);
        var module = new AirModule("normalization", [new(signature, overflow, expression)]);
        return Validator.Approve(Validator.Validate(module), new("normalization", [new(signature, overflow)]));
    }

    private static ApprovedModule Lower(ApprovedModule original) =>
        Validator.Approve(Validator.Validate(original.Validated.Module with { Functions = CanonicalLowering.Lower(original) },
            original.Validated.ExternalMethods), original.Contract);

    private static void CheckIdempotence(ApprovedModule normalized)
    {
        Assert.Equal(CanonicalJson.Module(normalized.Validated.Module), CanonicalJson.Module(Lower(normalized).Validated.Module));
        Assert.Equal(normalized.Contract, Lower(normalized).Contract);
    }

    private static void Check(bool succeeds, int expected, ApprovedModule original, ApprovedModule lowered,
        params AirValue[] values)
    {
        var args = values.ToImmutableArray();
        var before = Interpreter.Run(original.Validated, Entry, args);
        var after = Interpreter.Run(lowered.Validated, Entry, args);
        Assert.Equal(before, after);
        Assert.Equal(succeeds ? new(AirValue.From(expected), null) : new EvaluationResult(null, "overflow"), after);
    }

    private string Id() => $"n{++nextId}";
    private Argument Arg(string parameter) => new(Id(), parameter);
    private Constant Int(int value) => new(Id(), AirValue.From(value));
    private Constant Flag(bool value) => new(Id(), AirValue.From(value));
    private Binary Binary(BinaryOperator op, Expression left, Expression right) => new(Id(), op, left, right);
    private Conditional If(Expression condition, Expression yes, Expression no) => new(Id(), condition, yes, no);
}
