using System.Text.Json;

namespace AIRSharp;

internal static class BuildCommand
{
    public static object Run(CheckedInput input, string backend, string destination)
    {
        var tools = new Toolchain();
        using var output = new StagedOutput(destination);
        string stage = output.DirectoryPath;
        try
        {
            string assembly = Path.Combine(stage, "module.dll");
            var outputs = new List<string> { "module.dll" };
            try
            {
                if (backend == "csharp")
                {
                    File.WriteAllText(Path.Combine(stage, "generated.cs"), CSharpBackend.Generate(input.Approved));
                    outputs.Add("generated.cs");
                    tools.Compile(stage);
                }
                else
                    CilBackend.Emit(input.Approved, assembly);
            }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException or InvalidOperationException)
            {
                throw new AirException("AIR4001", "The backend could not generate its outputs.");
            }

            AssemblyVerifier.Verify(input.Approved, assembly, tools.FrameworkAssembly(backend));
            tools.VerifyIl(assembly, backend);

            var receipt = new
            {
                receiptVersion = "0.1",
                backend,
                targetFramework = "net10.0",
                toolVersions = new { air = "0.1.0-prototype", sdk = Toolchain.SdkVersion, ilVerify = Toolchain.IlVerifyVersion },
                ir = new { input.Hashes.RawSha256, input.Hashes.CanonicalSha256, input.Hashes.Bodies },
                contract = new { input.ContractRawSha256, input.ContractCanonicalSha256, input.ExpectedSha256 },
                phases = new { validation = "pass", generation = "pass", metadata = "pass", ilVerify = "pass", conformance = "not-run" },
                diagnostics = Array.Empty<Diagnostic>(),
                artifacts = outputs.Select(file => new { path = file, sha256 = AirFormat.Hash(File.ReadAllBytes(Path.Combine(stage, file))) }).ToArray(),
                corpusSha256 = (string?)null
            };
            File.WriteAllText(Path.Combine(stage, "receipt.json"), JsonSerializer.Serialize(receipt, Program.IndentedJson));
            output.Publish();
            return new { status = "ok", output = output.Destination, receipt };
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            throw new AirException("AIR4003", "The verified output directory could not be published locally.");
        }
    }
}
