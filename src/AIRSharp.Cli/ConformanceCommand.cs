using System.Collections.Immutable;
using System.Text.Json;

namespace AIRSharp;

internal static class ConformanceCommand
{
    internal sealed record CheckedCase(string Id, Signature Signature, ImmutableArray<AirValue> Arguments,
        EvaluationResult Expected, string Path);

    internal static List<CheckedCase> ReadCases(ValidatedModule module, string casesPath, string? expectedHash)
    {
        var bytes = Input.Read(casesPath, "AIR3001");
        AirFormat.VerifyExpectedHash(bytes, expectedHash, "/cases");
        using var document = JsonInput.ReadDocument(bytes);
        var ids = new HashSet<string>(StringComparer.Ordinal);
        var tests = new List<CheckedCase>();

        foreach (var (element, path) in JsonInput.Array(document.RootElement, "", 1, 4096))
        {
            var test = new JsonInput.Fields(element, path);
            test.Require("caseId", "function", "arguments", "expected");
            string id = JsonInput.Identifier(test["caseId"], path + "/caseId");
            if (!ids.Add(id))
                throw new AirException("AIR1001", "Duplicate conformance case ID.", path + "/caseId");
            string function = JsonInput.Identifier(test["function"], path + "/function");
            if (!module.Functions.TryGetValue(function, out var body))
                throw new AirException("AIR2002", "Unknown conformance function.", path + "/function");

            var signature = body.Signature;
            var arguments = ImmutableArray.CreateBuilder<AirValue>();
            foreach (var (arg, argumentPath) in JsonInput.Array(test["arguments"], path + "/arguments",
                         signature.Parameters.Length, signature.Parameters.Length))
                arguments.Add(JsonInput.ReadValue(arg, signature.Parameters[arguments.Count].Type, argumentPath));
            var expected = ReadExpected(test["expected"], signature.Returns, path + "/expected");
            var operands = arguments.ToImmutable();
            tests.Add(new(id, signature, operands, expected, path));
        }
        return tests;
    }

    public static object Run(CheckedInput input, string casesPath, string? expectedHash, string output)
    {
        if (Directory.Exists(output) || File.Exists(output))
            throw new AirException("AIR4003", "The output directory must be new.");

        var module = input.Approved.Validated;
        var tests = ReadCases(module, casesPath, expectedHash);
        var references = new Dictionary<string, EvaluationResult>(StringComparer.Ordinal);
        foreach (var test in tests)
        {
            var reference = Interpreter.Run(module, test.Signature.Id, test.Arguments);
            if (reference != test.Expected)
                throw new AirException("AIR5001", "Reference evaluation differs from the supplied expectation.",
                    test.Path + "/expected", test.Signature.Id);
            references.Add(test.Id, reference);
        }

        IsolatedRunner runner;
        try { runner = new IsolatedRunner(); }
        catch (AirException error) when (error.ExitStatus == 5)
        {
            throw new AirException("AIR5002", $"Reference results matched {tests.Count} cases. {error.Message}",
                "/executionEnvironment");
        }

        using var stage = new StagedOutput(output);
        string csharpDirectory = Path.Combine(stage.DirectoryPath, "csharp");
        string cilDirectory = Path.Combine(stage.DirectoryPath, "cil");
        BuildCommand.Run(input, "csharp", csharpDirectory);
        BuildCommand.Run(input, "cil", cilDirectory);
        string csharp = Path.Combine(csharpDirectory, "module.dll");
        string cil = Path.Combine(cilDirectory, "module.dll");

        var results = new List<object>(tests.Count);
        foreach (var test in tests)
        {
            var csharpResult = runner.Execute(csharp, test.Signature, test.Arguments);
            var cilResult = runner.Execute(cil, test.Signature, test.Arguments);
            if (csharpResult != test.Expected || cilResult != test.Expected)
                throw new AirException("AIR5001", "Assembly execution differed from the supplied expectation.",
                    test.Path + "/expected", test.Signature.Id);
            results.Add(new
            {
                caseId = test.Id,
                function = test.Signature.Id,
                expected = Result(test.Expected),
                reference = Result(references[test.Id]),
                csharp = Result(csharpResult),
                cil = Result(cilResult)
            });
        }

        var receipt = new
        {
            receiptVersion = "0.1",
            status = "pass",
            executionEnvironment = new
            {
                name = runner.EnvironmentDescription,
                runtime = IsolatedRunner.LinuxRuntime,
                memoryBytes = 268_435_456,
                swapBytes = 0,
                maxTasks = 32,
                timePerInvocationSeconds = 2,
                networkNamespace = "isolated",
                uid = 65534
            },
            corpusSha256 = expectedHash,
            contractSha256 = input.ContractRawSha256,
            irSha256 = input.Hashes.CanonicalSha256,
            caseCount = results.Count,
            cases = results
        };
        File.WriteAllText(Path.Combine(stage.DirectoryPath, "conformance.json"),
            JsonSerializer.Serialize(receipt, Program.IndentedJson));
        stage.Publish();
        return new { status = "ok", output = stage.Destination, caseCount = results.Count, corpusSha256 = expectedHash };
    }

    internal static EvaluationResult ReadExpected(JsonElement element, AirType type, string path)
    {
        var result = new JsonInput.Fields(element, path);
        if (result.Has("value"))
        {
            result.Require("value");
            return new(JsonInput.ReadValue(result["value"], type, path + "/value"), null);
        }

        result.Require("failure");
        if (JsonInput.String(result["failure"], path + "/failure") != "overflow")
            throw new AirException("AIR1001", "Only overflow is a valid business failure.", path + "/failure");
        return new(null, "overflow");
    }

    internal static object Result(EvaluationResult result) => result.Value is { } value
        ? new { value = value.Type == AirType.Bool ? (object)value.Boolean : value.Integer }
        : new { failure = result.Failure };
}
