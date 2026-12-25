using System.Collections.Immutable;
using System.Text;
using System.Text.Json;
using AIRSharp;
using AIRSharp.Experiment;

if (args is not [var arm, var candidate, var contractPath, var contractHash, var casesPath, var casesHash, var stagePath] ||
    arm is not ("csharp" or "air"))
    return 1;

string phase = "policy";
try
{
    var contractBytes = Input.Read(contractPath, "AIR3001");
    var casesBytes = Input.Read(casesPath, "AIR3001");
    AirFormat.VerifyExpectedHash(contractBytes, contractHash, "/contract");
    AirFormat.VerifyExpectedHash(casesBytes, casesHash, "/cases");
    var contract = JsonInput.ReadContract(contractBytes);
    var target = contract.Functions.Single();
    string? source = null;
    CheckedInput? checkedInput = null;
    if (arm == "csharp")
        source = DirectCSharp.Check(new UTF8Encoding(false, true).GetString(JsonInput.ReadBounded(candidate)), target);
    else
        checkedInput = Input.WithContract(candidate, contractPath, contractHash);

    phase = "build";
    using var scratch = new StagedOutput(stagePath);
    string assembly;
    if (checkedInput is not null)
    {
        string output = Path.Combine(scratch.DirectoryPath, "air-csharp");
        BuildCommand.Run(checkedInput, "csharp", output);
        assembly = Path.Combine(output, "module.dll");
    }
    else
    {
        assembly = Path.Combine(scratch.DirectoryPath, "module.dll");
        File.WriteAllText(Path.Combine(scratch.DirectoryPath, "generated.cs"), source!);
        var tools = new Toolchain();
        tools.Compile(scratch.DirectoryPath);
        AssemblyVerifier.Verify(contract, assembly, tools.FrameworkAssembly("csharp"));
        tools.VerifyIl(assembly, "csharp");
    }

    phase = "behavior";
    var runner = new IsolatedRunner();
    using var cases = JsonInput.ReadDocument(casesBytes);
    int count = 0, mismatches = 0;
    foreach (var (row, location) in JsonInput.Array(cases.RootElement, "", 1, 64))
    {
        var test = new JsonInput.Fields(row, location);
        test.Require("caseId", "function", "arguments", "expected");
        var sig = target.Signature;
        if (JsonInput.String(test["function"], location + "/function") != sig.Id)
            throw new StudyException("ST1001", "Case refers to a different function.");
        var values = ImmutableArray.CreateBuilder<AirValue>();
        foreach (var (value, path) in JsonInput.Array(test["arguments"], location + "/arguments", sig.Parameters.Length, sig.Parameters.Length))
            values.Add(JsonInput.ReadValue(value, sig.Parameters[values.Count].Type, path));
        var expected = ConformanceCommand.ReadExpected(test["expected"], sig.Returns, location + "/expected");
        var actual = runner.Execute(assembly, sig, values.ToImmutable());
        count++;
        if (actual != expected)
            mismatches++;
    }

    if (mismatches != 0)
    {
        Emit(new { status = "rejected", phase, code = "AIR5001", cases = count, mismatches });
        return 5;
    }
    Emit(new { status = "accepted", phase, cases = count, mismatches });
    return 0;
}
catch (StudyException error)
{
    Emit(new { status = "rejected", phase, code = error.Code, message = error.Message });
    return 3;
}
catch (AirException error)
{
    Emit(new { status = "rejected", phase, code = error.Diagnostic.Code, message = error.Message, path = error.Diagnostic.Path });
    return error.ExitStatus;
}

static void Emit(object value) => Console.WriteLine(JsonSerializer.Serialize(value));

internal sealed class StudyException(string code, string message) : Exception(message)
{
    public string Code { get; } = code;
}
