using System.Diagnostics;
using System.Reflection;
using System.Text.Json;

namespace AIRSharp;

internal static class ExternalConformance
{
    public static object Run(CheckedInput input, ExternalApproval approval, string casesPath, string casesHash, string output)
    {
        if (Directory.Exists(output) || File.Exists(output))
            throw new AirException("AIR4003", "The output directory must be new.");

        var module = input.Approved.Validated;
        var tests = ConformanceCommand.ReadCases(module, casesPath, casesHash);
        var tools = new Toolchain();
        ManagedMetadata.VerifyLibraries(approval.Images, AssemblyName.GetAssemblyName(tools.FrameworkAssembly("csharp")),
            approval.Methods.Values);
        var runner = new IsolatedRunner();
        using var stage = new StagedOutput(output);
        string assets = Path.Combine(stage.DirectoryPath, "assets");
        string[] dependencies = approval.Stage(assets);
        string assetHash = AirFormat.Hash(File.ReadAllBytes(Path.Combine(assets, "assets.json")));
        foreach (string library in dependencies)
            tools.VerifyIl(library, "csharp", dependencies.Where(path => path != library));

        var csharp = Build("csharp", stage.DirectoryPath, tools, input, approval, dependencies);
        var cil = Build("cil", stage.DirectoryPath, tools, input, approval, dependencies);
        var results = new List<object>();
        foreach (var test in tests)
        {
            var referenceCalls = new List<object>();
            var referenceAssets = new Dictionary<string, string>(StringComparer.Ordinal);
            var elapsed = Stopwatch.StartNew();
            var reference = Interpreter.Run(module, test.Signature.Id, test.Arguments, (method, arguments) =>
            {
                if (referenceCalls.Count >= 16 || elapsed.Elapsed >= TimeSpan.FromSeconds(20))
                    throw new AirException("AIR5002", "External reference evaluation budget exhausted.");
                var observation = runner.ExecuteExternal("reference", method.Member, method.Returns,
                    arguments, assets, assetHash, method);
                string file = method.Assembly + ".dll";
                if (!observation.LoadedAssets!.TryGetValue(file, out var loadedHash) ||
                    loadedHash != approval.Assets.Single(asset => asset.File == file).Sha256)
                    throw new AirException("AIR5002", "Isolated reference did not load the approved target.");
                referenceCalls.Add(new { target = ManagedMethod.Of(method), observation.LoadedAssets });
                foreach (var (loadedFile, hash) in observation.LoadedAssets)
                    referenceAssets[loadedFile] = hash;
                if (observation.Result.Value is { } value)
                    return value;
                if (method.AllowsOverflow && observation.Result.Failure == "overflow")
                    throw new OverflowException();
                throw new AirException("AIR5002", "The reference adapter observed an unapproved failure.");
            });
            var fromCSharp = runner.ExecuteExternal(csharp, test.Signature.Name, test.Signature.Returns,
                test.Arguments, assets, assetHash);
            var fromCil = runner.ExecuteExternal(cil, test.Signature.Name, test.Signature.Returns,
                test.Arguments, assets, assetHash);
            if (reference != test.Expected || fromCSharp.Result != test.Expected || fromCil.Result != test.Expected ||
                !IncludesReferenceLoads(referenceAssets, fromCSharp) || !IncludesReferenceLoads(referenceAssets, fromCil))
                throw new AirException("AIR5001", "An external invocation differed in result or dependency binding.",
                    test.Path + "/expected", test.Signature.Id);
            results.Add(new
            {
                caseId = test.Id,
                function = test.Signature.Id,
                arguments = test.Arguments.Select(arg => arg.Type == AirType.Bool ? (object)arg.Boolean : arg.Integer),
                expected = ConformanceCommand.Result(test.Expected),
                reference = ConformanceCommand.Result(reference),
                csharp = ConformanceCommand.Result(fromCSharp.Result),
                cil = ConformanceCommand.Result(fromCil.Result),
                referenceCalls,
                csharpLoadedAssets = fromCSharp.LoadedAssets,
                cilLoadedAssets = fromCil.LoadedAssets
            });
        }

        var report = new
        {
            receiptVersion = "0.2",
            status = "pass",
            approval.Source,
            approval.LockSha256,
            externalContractSha256 = approval.Sha256,
            assetsManifestSha256 = assetHash,
            contractSha256 = input.ContractRawSha256,
            irSha256 = input.Hashes.CanonicalSha256,
            corpusSha256 = casesHash,
            executionEnvironment = new { runner.EnvironmentDescription, runtime = IsolatedRunner.LinuxRuntime,
                uid = 65534, memoryBytes = 268_435_456, maxTasks = 32, timePerInvocationSeconds = 2 },
            caseCount = results.Count,
            cases = results
        };
        File.WriteAllText(Path.Combine(stage.DirectoryPath, "canonical.air.json"),
            System.Text.Encoding.UTF8.GetString(CanonicalJson.Module(module.Module)));
        File.WriteAllText(Path.Combine(stage.DirectoryPath, "conformance.json"), JsonSerializer.Serialize(report, Program.IndentedJson));
        stage.Publish();
        return new { status = "ok", output = stage.Destination, caseCount = results.Count };
    }

    private static bool IncludesReferenceLoads(Dictionary<string, string> referenceAssets, IsolatedObservation backend) =>
        referenceAssets.All(pair => backend.LoadedAssets!.TryGetValue(pair.Key, out var hash) && hash == pair.Value);

    private static string Build(string backend, string root, Toolchain tools, CheckedInput input, ExternalApproval approval,
        string[] dependencies)
    {
        string output = Path.Combine(root, backend);
        Directory.CreateDirectory(output);
        string assembly = Path.Combine(output, "module.dll");
        if (backend == "csharp")
        {
            File.WriteAllText(Path.Combine(output, "generated.cs"), CSharpBackend.Generate(input.Approved));
            tools.Compile(output, dependencies);
        }
        else
        {
            var core = tools.FrameworkAssembly("cil");
            var facade = Path.Combine(Path.GetDirectoryName(core)!, "System.Runtime.dll");
            var resolver = new PathAssemblyResolver([core, facade, .. dependencies]);
            using var context = new MetadataLoadContext(resolver, "System.Private.CoreLib");
            var paths = approval.Assets.Zip(dependencies).ToDictionary(pair => pair.First.Name, pair => pair.Second);
            CilBackend.Emit(input.Approved, assembly, method =>
            {
                var metadata = context.LoadFromAssemblyPath(paths[method.Assembly]);
                var type = metadata.GetType(method.Type, throwOnError: true)!;
                var parameters = method.Parameters.Select(p => context.CoreAssembly!
                    .GetType(p == AirType.Bool ? "System.Boolean" : "System.Int32", throwOnError: true)!).ToArray();
                return type.GetMethod(method.Member, BindingFlags.Public | BindingFlags.Static | BindingFlags.DeclaredOnly,
                    binder: null, parameters, modifiers: null)
                    ?? throw new AirException("AIR4002", "The approved CIL target could not be resolved.");
            }, context.CoreAssembly);
        }

        var calls = AssemblyVerifier.Verify(input.Approved.Contract, assembly, tools.FrameworkAssembly(backend),
            approval.Identities, input.Approved.Validated.ExternalMethods.Values);
        tools.VerifyIl(assembly, backend, dependencies);
        var receipt = new
        {
            backend,
            sdk = Toolchain.SdkVersion,
            ilVerify = Toolchain.IlVerifyVersion,
            externalContractSha256 = approval.Sha256,
            moduleSha256 = AirFormat.Hash(File.ReadAllBytes(assembly)),
            phases = new { dependencyMetadata = "pass", dependencyIlVerify = "pass", metadata = "pass", ilVerify = "pass" },
            calls
        };
        File.WriteAllText(Path.Combine(output, "receipt.json"), JsonSerializer.Serialize(receipt, Program.IndentedJson));
        return assembly;
    }
}
