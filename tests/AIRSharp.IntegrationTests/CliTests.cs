using System.Diagnostics;
using System.Reflection;
using System.Reflection.Emit;
using System.Security.Cryptography;
using System.Text.Json;
using System.Text.Json.Nodes;
using Xunit;

namespace AIRSharp.Tests;

public sealed class CliTests : IDisposable
{
    private const string ContractHash = "b4bc51495997a232ec2c2662b39d6c582fbe77303d5c85ac9f9084781155aa31";
    private const string CasesHash = "6e1105843d4d48d553539f812b0f45335f1a68256527b51f3196eed358dae48b";
    private readonly string root = FindRoot();
    private readonly string workspace;

    public CliTests()
    {
        workspace = Path.Combine(root, "artifacts", "tests", Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(workspace);
    }

    [Fact]
    public void IlVerifyRejectsAReturnWithNoValueOnTheEvaluationStack()
    {
        var assembly = new PersistedAssemblyBuilder(new AssemblyName("module"), typeof(object).Assembly);
        var exports = assembly.DefineDynamicModule("module.dll").DefineType(
            AirFormat.ExportNamespace + "." + AirFormat.ExportType,
            TypeAttributes.Public | TypeAttributes.Abstract | TypeAttributes.Sealed);
        var method = exports.DefineMethod("Result", MethodAttributes.Public | MethodAttributes.Static |
            MethodAttributes.HideBySig, typeof(int), Type.EmptyTypes);
        method.GetILGenerator().Emit(OpCodes.Ret);
        exports.CreateType();
        string path = Path.Combine(workspace, "invalid.module.dll");
        assembly.Save(path);

        var contract = new ApprovedContract("verification_probe",
            [new(new("result", "Result", [], AirType.I32), false)]);
        var toolchain = new Toolchain();
        AssemblyVerifier.Verify(contract, path, toolchain.FrameworkAssembly("cil"));
        var error = Assert.Throws<AirException>(() => toolchain.VerifyIl(path, "cil"));
        Assert.Equal("AIR4002", error.Diagnostic.Code);
        Assert.False(File.Exists(Path.Combine(workspace, "receipt.json")));
    }

    [Theory]
    [InlineData("csharp")]
    [InlineData("cil")]
    public async Task BuildsAreVerifiedAndNeverOverwriteExistingOutput(string backend)
    {
        string output = Path.Combine(workspace, backend);
        var options = new[] { "--backend", backend, "--out", output };
        var initial = await Run(Approved("build", "sample.air.json", options));
        Assert.True(initial.ExitCode == 0, initial.Json);
        Assert.Equal(backend == "csharp", File.Exists(Path.Combine(output, "generated.cs")));
        string artifact = Path.Combine(output, "module.dll");
        string hash = FileHash(artifact);
        string receiptPath = Path.Combine(output, "receipt.json");
        using var receipt = JsonDocument.Parse(File.ReadAllText(receiptPath));
        var phases = receipt.RootElement.GetProperty("phases");
        Assert.Equal("pass", phases.GetProperty("metadata").GetString());
        Assert.Equal("pass", phases.GetProperty("ilVerify").GetString());
        Assert.Equal("not-run", phases.GetProperty("conformance").GetString());
        Assert.Equal(hash, receipt.RootElement.GetProperty("artifacts")[0].GetProperty("sha256").GetString());

        string originalReceipt = FileHash(receiptPath);
        var repeated = await Run(Approved("build", "sample.air.json", options));
        AssertError(repeated, 4, "AIR4003");
        Assert.Equal(hash, FileHash(artifact));
        Assert.Equal(originalReceipt, FileHash(receiptPath));
        Assert.Empty(Directory.GetDirectories(workspace, ".air-stage-*"));
        Assert.Equal(ContractHash, FileHash(Fixture("sample.contract.json")));
    }

    [Theory]
    [InlineData("invalid-op.air.json", 2, "AIR1001")]
    [InlineData("invalid-type.air.json", 2, "AIR2001")]
    [InlineData("invalid-recursion.air.json", 2, "AIR2003")]
    [InlineData("invalid-contract.air.json", 3, "AIR3002")]
    [InlineData("invalid-failures.air.json", 3, "AIR3003")]
    public async Task InvalidInputsNeverPublish(string fixture, int exitCode, string errorCode)
    {
        string output = Path.Combine(workspace, "rejected");
        var result = await Run(Approved("build", fixture, "--backend", "cil", "--out", output));
        AssertError(result, exitCode, errorCode);
        Assert.Empty(Directory.EnumerateFileSystemEntries(workspace));
    }

    [Fact]
    public async Task IncorrectOrMissingApprovalIsRejectedAndValidApprovalPasses()
    {
        var wrong = await Run("validate", Fixture("sample.air.json"), "--contract", Fixture("sample.contract.json"),
            "--approved-sha256", new string('0', 64), "--json");
        AssertError(wrong, 3, "AIR3001");
        var missing = await Run("validate", Fixture("sample.air.json"), "--contract", Fixture("sample.contract.json"), "--json");
        AssertError(missing, 3, "AIR3001");
        var valid = await Run(Approved("validate", "sample.air.json"));
        Assert.True(valid.ExitCode == 0, valid.Json);
        using var document = JsonDocument.Parse(valid.Json);
        Assert.Equal(ContractHash, document.RootElement.GetProperty("contract").GetProperty("expectedSha256").GetString());
    }

    [Fact]
    public async Task CompareReportsChangedBodyByFunctionId()
    {
        string before = Fixture("sample.air.json");
        var edited = JsonNode.Parse(File.ReadAllText(before))!;
        edited["functions"]![1]!["body"]!["else"]!["value"] = 2;
        string after = Path.Combine(workspace, "after.air.json");
        File.WriteAllText(after, edited.ToJsonString());
        var result = await Run("compare", "--before", before, "--after", after, "--json");
        Assert.True(result.ExitCode == 0, result.Json);
        using var document = JsonDocument.Parse(result.Json);
        var change = Assert.Single(document.RootElement.GetProperty("changes").EnumerateArray());
        Assert.Equal("choose", change.GetProperty("functionId").GetString());
        Assert.Equal("body", Assert.Single(change.GetProperty("kinds").EnumerateArray()).GetString());
    }

    [Fact]
    public async Task ThreeCleanBuildsReproduceCanonicalIrAndCSharpSource()
    {
        var irHashes = new HashSet<string>();
        var sourceHashes = new HashSet<string>();
        for (int index = 1; index <= 3; index++)
        {
            string output = Path.Combine(workspace, $"rebuild-{index}");
            var result = await Run(Approved("build", "sample.air.json", "--backend", "csharp", "--out", output));
            Assert.True(result.ExitCode == 0, result.Json);
            using var receipt = JsonDocument.Parse(File.ReadAllText(Path.Combine(output, "receipt.json")));
            irHashes.Add(receipt.RootElement.GetProperty("ir").GetProperty("canonicalSha256").GetString()!);
            sourceHashes.Add(FileHash(Path.Combine(output, "generated.cs")));
        }
        Assert.Single(irHashes);
        Assert.Single(sourceHashes);
    }

    [Fact]
    public async Task ConformanceFailsClosedAfterTenReferenceMatches()
    {
        string output = Path.Combine(workspace, "not-published");
        var result = await Run(Approved("conformance", "sample.air.json", "--cases", Fixture("sample.cases.json"),
            "--approved-cases-sha256", CasesHash, "--out", output));
        AssertError(result, 5, "AIR5002");
        Assert.Contains("matched 10 cases", result.Json, StringComparison.Ordinal);
        Assert.Empty(Directory.EnumerateFileSystemEntries(workspace));
    }

    [Fact]
    public async Task WasmBuildRequiresVerifiedIsolationAndPublishesNothingOnFailure()
    {
        string output = Path.Combine(workspace, "wasm");
        var result = await Run(Approved("build", "sample.air.json", "--backend", "wasm", "--out", output));
        AssertError(result, 5, "AIR5002");
        Assert.Empty(Directory.EnumerateFileSystemEntries(workspace));
    }

    [Fact]
    public async Task WasmBuildRejectsUnapprovedOperandsBeforeLaunchingAnEngine()
    {
        string output = Path.Combine(workspace, "wasm");
        var result = await Run(Approved("build", "invalid-type.air.json", "--backend", "wasm", "--out", output));
        AssertError(result, 2, "AIR2001");
        Assert.Empty(Directory.EnumerateFileSystemEntries(workspace));
    }

    [Fact]
    public void WasmEmissionIsDeterministicAndUsesTheCommonApprovedModule()
    {
        var input = Input.WithContract(Fixture("sample.air.json"), Fixture("sample.contract.json"), ContractHash);
        byte[] first = WasmBackend.Generate(input.Approved);
        byte[] second = WasmBackend.Generate(input.Approved);
        Assert.Equal(new byte[] { 0, 0x61, 0x73, 0x6d, 1, 0, 0, 0 }, first[..8]);
        Assert.Equal(first, second);
    }

    private async Task<(int ExitCode, string Json)> Run(params string[] arguments)
    {
        string configuration = new DirectoryInfo(AppContext.BaseDirectory).Parent!.Name;
        string executable = OperatingSystem.IsWindows() ? "air.exe" : "air";
        var start = new ProcessStartInfo(Path.Combine(root, "src", "AIRSharp.Cli", "bin", configuration, "net10.0", executable))
        {
            WorkingDirectory = workspace,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            UseShellExecute = false
        };
        start.Environment.Remove("AIRSHARP_ISOLATION");
        foreach (string argument in arguments)
            start.ArgumentList.Add(argument);
        using var process = Process.Start(start)!;
        var stdout = process.StandardOutput.ReadToEndAsync();
        var stderr = process.StandardError.ReadToEndAsync();
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(60));
        try
        {
            await process.WaitForExitAsync(timeout.Token);
            string text = await stdout.WaitAsync(timeout.Token);
            Assert.True(!string.IsNullOrWhiteSpace(text), await stderr.WaitAsync(timeout.Token));
            return (process.ExitCode, text);
        }
        catch (OperationCanceledException)
        {
            if (!process.HasExited)
                process.Kill(entireProcessTree: true);
            throw;
        }
    }

    private static void AssertError((int ExitCode, string Json) result, int exitCode, string code)
    {
        Assert.True(result.ExitCode == exitCode, result.Json);
        using var json = JsonDocument.Parse(result.Json);
        Assert.Equal(code, json.RootElement.GetProperty("diagnostics")[0].GetProperty("code").GetString());
        Assert.False(json.RootElement.TryGetProperty("output", out _));
    }

    private string[] Approved(string command, string fixture, params string[] options) =>
        [command, Fixture(fixture), "--contract", Fixture("sample.contract.json"), "--approved-sha256", ContractHash, .. options, "--json"];

    private string Fixture(string name) => Path.Combine(root, "specs", "001-air-core", "fixtures", name);
    private static string FileHash(string path) => Convert.ToHexStringLower(SHA256.HashData(File.ReadAllBytes(path)));

    private static string FindRoot()
    {
        for (var cursor = new DirectoryInfo(AppContext.BaseDirectory); cursor is not null; cursor = cursor.Parent)
            if (File.Exists(Path.Combine(cursor.FullName, "AIRSharp.sln")))
                return cursor.FullName;
        throw new DirectoryNotFoundException("AIRSharp checkout is required to run the CLI integration suite.");
    }

    public void Dispose() => Directory.Delete(workspace, recursive: true);
}
