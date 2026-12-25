using System.Diagnostics;
using System.Text.Json;

namespace AIRSharp;

internal static class WasmCommand
{
    public static object Build(CheckedInput input, string output)
    {
        using var stage = new StagedOutput(output);
        string module = Emit(input, stage.DirectoryPath);
        WasmIsolation.Run(input.Approved, module, []);
        var receipt = WriteReceipt(input, module, conformance: false);
        stage.Publish();
        return new { status = "ok", output = stage.Destination, receipt };
    }

    public static object Conformance(CheckedInput input, string casesPath, string casesHash, string output, bool compareCil)
    {
        var tests = ConformanceCommand.ReadCases(input.Approved.Validated, casesPath, casesHash);
        var reference = tests.Select(test => Interpreter.Run(input.Approved.Validated, test.Signature.Id, test.Arguments)).ToArray();
        using var stage = new StagedOutput(output);
        string module = Emit(input, stage.DirectoryPath);
        var wasm = WasmIsolation.Run(input.Approved, module, tests);

        IsolatedRunner? cilRunner = compareCil ? new IsolatedRunner() : null;
        string cilDir = Path.Combine(stage.DirectoryPath, "cil");
        if (compareCil)
            BuildCommand.Run(input, "cil", cilDir);

        var rows = new List<object>();
        for (int index = 0; index < tests.Count; index++)
        {
            var test = tests[index];
            var cil = cilRunner?.Execute(Path.Combine(cilDir, "module.dll"), test.Signature, test.Arguments);
            if (wasm[index] != test.Expected || reference[index] != test.Expected || (compareCil && cil != test.Expected))
                throw new AirException("AIR5001", "WebAssembly conformance differed from the supplied expectation.",
                    test.Path + "/expected", test.Signature.Id);
            rows.Add(new
            {
                caseId = test.Id,
                expected = ConformanceCommand.Result(test.Expected),
                reference = ConformanceCommand.Result(reference[index]),
                wasm = ConformanceCommand.Result(wasm[index]),
                cil = cil is null ? null : ConformanceCommand.Result(cil)
            });
        }

        WriteReceipt(input, module, conformance: true);
        var report = new
        {
            receiptVersion = "0.1",
            status = "pass",
            backend = "wasm",
            runtime = WasmIsolation.Version,
            corpusSha256 = casesHash,
            candidateSha256 = input.Hashes.RawSha256,
            comparison = compareCil ? "cil" : "reference",
            caseCount = rows.Count,
            cases = rows
        };
        File.WriteAllText(Path.Combine(stage.DirectoryPath, "conformance.json"), JsonSerializer.Serialize(report, Program.IndentedJson));
        stage.Publish();
        return new { status = "ok", output = stage.Destination, caseCount = rows.Count };
    }

    private static string Emit(CheckedInput input, string output)
    {
        string module = Path.Combine(output, "module.wasm");
        File.WriteAllBytes(module, WasmBackend.Generate(input.Approved));
        return module;
    }

    private static object WriteReceipt(CheckedInput input, string module, bool conformance)
    {
        var receipt = new
        {
            receiptVersion = "0.1",
            backend = "wasm",
            runtime = WasmIsolation.Version,
            target = "wasm32-core",
            ir = input.Hashes,
            contract = new { input.ContractRawSha256, input.ContractCanonicalSha256, input.ExpectedSha256 },
            phases = new { validation = "pass", generation = "pass", wasmValidation = "pass",
                conformance = conformance ? "pass" : "not-run" },
            artifacts = new[] { new { path = "module.wasm", sha256 = AirFormat.Hash(File.ReadAllBytes(module)) } }
        };
        File.WriteAllText(Path.Combine(Path.GetDirectoryName(module)!, "receipt.json"),
            JsonSerializer.Serialize(receipt, Program.IndentedJson));
        return receipt;
    }
}

internal static class WasmIsolation
{
    public const string Version = "Wasmtime 50.0.1";

    public static EvaluationResult[] Run(ApprovedModule approved, string module,
        IReadOnlyList<ConformanceCommand.CheckedCase> tests)
    {
        string mode = Environment.GetEnvironmentVariable("AIRSHARP_ISOLATION") ?? "";
        bool wsl = OperatingSystem.IsWindows() && mode == "wsl-ubuntu";
        if (!wsl && !(OperatingSystem.IsLinux() && mode == "linux-systemd"))
            throw Fault("No verified WebAssembly isolation runner is configured.");

        string root = Toolchain.FindRoot();
        string configuration = new DirectoryInfo(AppContext.BaseDirectory).Parent!.Name;
        string runner = Path.Combine(root, "src", "AIRSharp.WasmRunner", "bin", configuration, "net10.0");
        string script = Path.Combine(root, "scripts", "run-wasm-isolated.sh");
        if (!File.Exists(script) || !File.Exists(Path.Combine(runner, "AIRSharp.WasmRunner.dll")))
            throw Fault("The pinned project-local Wasmtime runner has not been built.");

        string request = Path.Combine(Path.GetDirectoryName(module)!, "wasm-request.json");
        File.WriteAllBytes(request, JsonSerializer.SerializeToUtf8Bytes(new
        {
            exports = approved.Validated.Module.Functions.Select(function => new
            {
                name = function.Signature.Name,
                parameters = function.Signature.Parameters.Select(parameter => TypeName(parameter.Type)),
                returns = TypeName(function.Signature.Returns),
                overflow = function.DeclaresOverflow
            }),
            cases = tests.Select(test => new
            {
                name = test.Signature.Name,
                arguments = test.Arguments.Select(argument => argument.Type == AirType.Bool ? (object)argument.Boolean : argument.Integer)
            })
        }));

        try
        {
            var start = new ProcessStartInfo(wsl ? Path.Combine(Environment.SystemDirectory, "wsl.exe") : "/bin/bash")
            {
                WorkingDirectory = root,
                UseShellExecute = false,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                CreateNoWindow = true
            };
            if (wsl)
                foreach (string argument in new[] { "-d", "Ubuntu", "--exec", "/bin/bash" })
                    start.ArgumentList.Add(argument);
            foreach (string argument in new[] { script, runner, module, request })
                start.ArgumentList.Add(wsl ? LinuxPath(argument) : argument);

            using var process = Process.Start(start) ?? throw Fault("The Wasmtime guest process could not start.");
            var stdout = process.StandardOutput.ReadToEndAsync();
            var stderr = process.StandardError.ReadToEndAsync();
            using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(25));
            try
            {
                process.WaitForExitAsync(timeout.Token).GetAwaiter().GetResult();
                Task.WhenAll(stdout, stderr).WaitAsync(timeout.Token).GetAwaiter().GetResult();
            }
            catch (OperationCanceledException)
            {
                if (!process.HasExited)
                    process.Kill(entireProcessTree: true);
                throw Fault("The host timed out waiting for the WebAssembly runner.");
            }

            if (process.ExitCode == 2)
                throw new AirException("AIR4002", "Wasmtime or the managed WebAssembly profile rejected the module.");
            if (process.ExitCode != 0)
                throw Fault($"The Wasmtime sandbox or execution failed (exit {process.ExitCode}).");
            using var result = JsonDocument.Parse(stdout.Result);
            var response = new JsonInput.Fields(result.RootElement, "/wasmResult");
            response.Require("status", "results");
            if (JsonInput.String(response["status"], "/wasmResult/status") != "ok")
                throw Fault("The Wasmtime runner did not report success.");
            return JsonInput.Array(response["results"], "/wasmResult/results", tests.Count, tests.Count)
                .Select((row, index) => ConformanceCommand.ReadExpected(row.Element, tests[index].Signature.Returns, row.Path))
                .ToArray();
        }
        catch (Exception error) when (error is JsonException or System.ComponentModel.Win32Exception ||
                                      error is AirException { ExitStatus: 2 } or AirException { ExitStatus: 3 })
        {
            throw Fault("The WebAssembly runner did not provide a valid result.");
        }
        finally
        {
            File.Delete(request);
        }
    }

    private static string TypeName(AirType type) => type == AirType.Bool ? "bool" : "i32";

    private static string LinuxPath(string path)
    {
        if (path is not [var drive, ':', '\\', ..] || !char.IsAsciiLetter(drive))
            throw Fault("WSL isolation requires a local drive path.");
        return "/mnt/" + char.ToLowerInvariant(drive) + "/" + path[3..].Replace('\\', '/');
    }

    private static AirException Fault(string message) => new("AIR5002", message, "/executionEnvironment");
}
