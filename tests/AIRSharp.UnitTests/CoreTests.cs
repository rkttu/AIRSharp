using System.Collections.Immutable;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using Xunit;

namespace AIRSharp.Tests;

public sealed class CoreTests
{
    private const string ContractHash = "b4bc51495997a232ec2c2662b39d6c582fbe77303d5c85ac9f9084781155aa31";
    private const string CasesHash = "6e1105843d4d48d553539f812b0f45335f1a68256527b51f3196eed358dae48b";
    private static byte[] Fixture(string name) => File.ReadAllBytes(Path.Combine(AppContext.BaseDirectory, "fixtures", name));

    [Fact]
    public void SourceFixtureHashesArePinnedIndependentlyOfCandidate()
    {
        AirFormat.VerifyExpectedHash(Fixture("sample.contract.json"), ContractHash, "/contract");
        AirFormat.VerifyExpectedHash(Fixture("sample.cases.json"), CasesHash, "/cases");
        byte[] edited = [.. Fixture("sample.contract.json"), (byte)' '];
        var error = Assert.Throws<AirException>(() => AirFormat.VerifyExpectedHash(edited, ContractHash, "/contract"));
        Assert.Equal("AIR3001", error.Diagnostic.Code);
    }

    [Theory]
    [InlineData("invalid-type.air.json", "AIR2001")]
    [InlineData("invalid-op.air.json", "AIR1001")]
    [InlineData("invalid-recursion.air.json", "AIR2003")]
    [InlineData("invalid-contract.air.json", "AIR3002")]
    [InlineData("invalid-failures.air.json", "AIR3003")]
    public void RejectsUnmodifiedNegativeFixtures(string name, string code)
    {
        var error = Assert.Throws<AirException>(() => Approve(Fixture(name)));
        Assert.Equal(code, error.Diagnostic.Code);
        Assert.StartsWith("/functions/", error.Diagnostic.Path);
    }

    [Theory]
    [InlineData("duplicate-property", "AIR1001")]
    [InlineData("unknown-field", "AIR1001")]
    [InlineData("unknown-version", "AIR1001")]
    [InlineData("bom", "AIR1001")]
    [InlineData("oversized", "AIR1002")]
    [InlineData("excessive-json-depth", "AIR1002")]
    [InlineData("duplicate-node", "AIR2002")]
    [InlineData("exponent", "AIR1001")]
    [InlineData("decimal", "AIR1001")]
    [InlineData("external-effect", "AIR3002")]
    public void RejectsInvalidTokensAndLimitViolations(string kind, string code)
    {
        var sample = Fixture("sample.air.json");
        string source = Encoding.UTF8.GetString(sample);
        byte[] candidate = kind switch
        {
            "duplicate-property" => Encoding.UTF8.GetBytes(source.Insert(source.IndexOf('{') + 1, "\"schemaVersion\":\"0.1\",")),
            "unknown-field" => Encoding.UTF8.GetBytes(source.Insert(source.IndexOf('{') + 1, "\"externalCall\":\"ReadAllText\",")),
            "unknown-version" => Encoding.UTF8.GetBytes(source.Replace("\"0.1\"", "\"0.2\"", StringComparison.Ordinal)),
            "bom" => [0xEF, 0xBB, 0xBF, .. sample],
            "oversized" => new byte[AirFormat.DocumentBytes + 1],
            "excessive-json-depth" => Encoding.UTF8.GetBytes(new string('[', 129) + "0" + new string(']', 129)),
            "duplicate-node" => Encoding.UTF8.GetBytes(source.Replace("\"id\": \"right\"", "\"id\": \"left\"", StringComparison.Ordinal)),
            "exponent" => Encoding.UTF8.GetBytes(source.Replace("\"value\": 1", "\"value\": 1e0", StringComparison.Ordinal)),
            "decimal" => Encoding.UTF8.GetBytes(source.Replace("\"value\": 1", "\"value\": 1.0", StringComparison.Ordinal)),
            "external-effect" => Encoding.UTF8.GetBytes(source.Replace("\"effects\": []", "\"effects\": [\"io\"]", StringComparison.Ordinal)),
            _ => throw new ArgumentException(nameof(kind))
        };
        var error = Assert.Throws<AirException>(() => Approve(candidate));
        Assert.Equal(code, error.Diagnostic.Code);
    }

    [Fact]
    public void CanonicalizationIgnoresObjectOrderAndNegativeZeroButPreservesFunctionOrder()
    {
        byte[] sample = Fixture("sample.air.json");
        var original = Approve(sample).Validated.Module;
        var node = JsonNode.Parse(sample)!.AsObject();
        var reordered = new JsonObject(node.Reverse().Select(pair =>
            new KeyValuePair<string, JsonNode?>(pair.Key, pair.Value?.DeepClone())));
        string source = reordered.ToJsonString().Replace("\"value\":0", "\"value\":-0", StringComparison.Ordinal);
        var equivalent = Approve(Encoding.UTF8.GetBytes(source)).Validated.Module;
        Assert.Equal(CanonicalJson.Module(original), CanonicalJson.Module(equivalent));

        var functions = reordered["functions"]!.AsArray();
        var last = functions[^1]!;
        functions.RemoveAt(functions.Count - 1);
        functions.Insert(0, last);
        var permuted = Approve(Encoding.UTF8.GetBytes(reordered.ToJsonString())).Validated.Module;
        Assert.NotEqual(AirFormat.Hash(CanonicalJson.Module(original)), AirFormat.Hash(CanonicalJson.Module(permuted)));
    }

    [Fact]
    public void LibraryValidatorRejectsNamesUnsafeForGeneratedSource()
    {
        var valid = JsonInput.ReadModule(Fixture("sample.air.json"));
        var first = valid.Functions[0];
        var invalid = first with { Signature = first.Signature with { Name = "Evil() {}" } };
        var error = Assert.Throws<AirException>(() => Validator.Validate(valid with
        {
            Functions = valid.Functions.SetItem(0, invalid)
        }));
        Assert.Equal("AIR1001", error.Diagnostic.Code);
    }

    [Fact]
    public void RefusesToEvaluateAnExponentialCallGraphPastTheBudget()
    {
        var functions = ImmutableArray.CreateBuilder<AirFunction>();
        for (int index = 0; index < 18; index++)
        {
            string target = $"f{index - 1}";
            Expression body = index == 0
                ? new Constant("leaf", AirValue.From(true))
                : new Binary("join", BinaryOperator.Eq, new Call("left", target, []), new Call("right", target, []));
            functions.Add(new(new($"f{index}", $"F{index}", [], AirType.Bool), false, body));
        }
        var module = Validator.Validate(new("budget", functions.ToImmutable()));
        var error = Assert.Throws<AirException>(() => Interpreter.Run(module, "f17", []));
        Assert.Equal("AIR5002", error.Diagnostic.Code);
    }

    [Fact]
    public void ReferenceInterpreterMatchesAllTenProvidedExpectations()
    {
        var module = Approve(Fixture("sample.air.json")).Validated;
        using var cases = JsonDocument.Parse(Fixture("sample.cases.json"));
        Assert.Equal(10, cases.RootElement.GetArrayLength());
        foreach (var test in cases.RootElement.EnumerateArray())
        {
            string functionId = test.GetProperty("function").GetString()!;
            var args = test.GetProperty("arguments").EnumerateArray().Select(Value).ToImmutableArray();
            var expected = test.GetProperty("expected");
            var actual = Interpreter.Run(module, functionId, args);
            if (expected.TryGetProperty("value", out var value))
                Assert.Equal(new EvaluationResult(Value(value), null), actual);
            else
                Assert.Equal(new EvaluationResult(null, expected.GetProperty("failure").GetString()), actual);
        }
    }

    private static AirValue Value(JsonElement value) => value.ValueKind == JsonValueKind.Number
        ? AirValue.From(value.GetInt32())
        : AirValue.From(value.GetBoolean());

    private static ApprovedModule Approve(byte[] candidate) => Validator.Approve(
        Validator.Validate(JsonInput.ReadModule(candidate)),
        JsonInput.ReadContract(Fixture("sample.contract.json")));
}
