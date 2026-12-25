using System.Collections.Immutable;
using System.Diagnostics;
using System.Text.Json;

namespace AIRSharp;

internal sealed class IsolatedRunner
{
    public const string LinuxRuntime = "10.0.15";
    private readonly string script;
    private readonly string runner;
    private readonly bool wsl;
    public string EnvironmentDescription => wsl ? "WSL Ubuntu / bwrap / systemd user cgroup" : "Linux / bwrap / systemd user cgroup";

    public IsolatedRunner()
    {
        string root = Toolchain.FindRoot();
        string configuration = new DirectoryInfo(AppContext.BaseDirectory).Parent!.Name;
        string mode = Environment.GetEnvironmentVariable("AIRSHARP_ISOLATION") ?? "";
        wsl = OperatingSystem.IsWindows() && mode == "wsl-ubuntu";
        if (!wsl && !(OperatingSystem.IsLinux() && mode == "linux-systemd"))
            throw Fault("No verified isolated assembly runner is configured.");
        script = Path.Combine(root, "scripts", "run-isolated.sh");
        runner = Path.Combine(root, "src", "AIRSharp.SandboxRunner", "bin", configuration, "net10.0");
        if (!File.Exists(script) || !File.Exists(Path.Combine(runner, "AIRSharp.SandboxRunner.dll")))
            throw Fault("The project-local isolated runner has not been built.");
    }

    public EvaluationResult Execute(string module, Signature target, ImmutableArray<AirValue> arguments)
    {
        object[] values = arguments.Select(arg => arg.Type == AirType.Bool ? (object)arg.Boolean : arg.Integer).ToArray();
        string payload = Convert.ToBase64String(JsonSerializer.SerializeToUtf8Bytes(values));
        var start = new ProcessStartInfo(wsl ? Path.Combine(Environment.SystemDirectory, "wsl.exe") : "/bin/bash")
        {
            WorkingDirectory = Toolchain.FindRoot(),
            UseShellExecute = false,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            CreateNoWindow = true
        };
        if (wsl)
            foreach (string argument in new[] { "-d", "Ubuntu", "--exec", "/bin/bash" })
                start.ArgumentList.Add(argument);
        foreach (string argument in new[] { LinuxPath(script), LinuxPath(runner), LinuxPath(module), target.Name, payload })
            start.ArgumentList.Add(argument);
        try
        {
            using var process = Process.Start(start) ?? throw Fault("The isolated runner could not start.");
            var stdout = process.StandardOutput.ReadToEndAsync();
            var stderr = process.StandardError.ReadToEndAsync();
            using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(20));
            try
            {
                process.WaitForExitAsync(timeout.Token).GetAwaiter().GetResult();
                Task.WhenAll(stdout, stderr).WaitAsync(timeout.Token).GetAwaiter().GetResult();
            }
            catch (OperationCanceledException)
            {
                if (!process.HasExited)
                    process.Kill(entireProcessTree: true);
                throw Fault("The host timed out waiting for the isolated runner.");
            }

            if (process.ExitCode != 0)
                throw Fault($"The isolated runner failed its checks or execution (exit {process.ExitCode}).");
            using var document = JsonDocument.Parse(stdout.Result);
            return ConformanceCommand.ReadExpected(document.RootElement, target.Returns, "/isolatedResult");
        }
        catch (Exception error) when (error is JsonException or System.ComponentModel.Win32Exception ||
                                      error is AirException { ExitStatus: 2 } or AirException { ExitStatus: 3 })
        {
            throw Fault("The isolated runner did not provide a valid result.");
        }
    }

    private string LinuxPath(string windowsPath)
    {
        if (!wsl)
            return windowsPath;
        if (windowsPath is not [var drive, ':', '\\', ..] || !char.IsAsciiLetter(drive))
            throw Fault("WSL isolation expects local drive paths under /mnt.");
        return "/mnt/" + char.ToLowerInvariant(drive) + "/" + windowsPath[3..].Replace('\\', '/');
    }

    private static AirException Fault(string message) => new("AIR5002", message, "/executionEnvironment");
}
