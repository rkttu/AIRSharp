using AIRSharp;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;

if (args is not [var mode, var source, var contractPath, var expectedContractHash, var output])
    return 2;

try
{
    byte[] contractBytes = File.ReadAllBytes(contractPath);
    AirFormat.VerifyExpectedHash(contractBytes, expectedContractHash, "/contract");
    var contract = JsonInput.ReadContract(contractBytes);
    string core = typeof(object).Assembly.Location;
    if (mode == "air")
    {
        var module = JsonInput.ReadModule(File.ReadAllBytes(source));
        var approved = Validator.Approve(Validator.Validate(module), contract);
        CilBackend.Emit(approved, output);
    }
    else if (mode == "cs")
    {
        var compilation = CSharpCompilation.Create("ScaleRules",
            [CSharpSyntaxTree.ParseText(File.ReadAllText(source))],
            [MetadataReference.CreateFromFile(core)],
            new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary,
                optimizationLevel: OptimizationLevel.Release, checkOverflow: true, deterministic: true));
        var emitted = compilation.Emit(output);
        if (!emitted.Success)
            throw new InvalidOperationException(string.Join(Environment.NewLine,
                emitted.Diagnostics.Where(d => d.Severity == DiagnosticSeverity.Error)));
    }
    else
    {
        return 2;
    }
    AssemblyVerifier.Verify(contract, output, core);
    Console.WriteLine(AirFormat.Hash(File.ReadAllBytes(output)));
    return 0;
}
catch (Exception failure) when (failure is AirException or IOException or InvalidOperationException)
{
    Console.Error.WriteLine(failure.Message);
    return 1;
}
