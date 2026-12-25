using System.Diagnostics;
using System.Text.Json;

namespace AIRSharp;

internal sealed class Toolchain
{
    public const string SdkVersion = "10.0.405";
    public const string FrameworkVersion = "10.0.16";
    public const string IlVerifyVersion = "10.0.16";

    private readonly string root;
    private readonly string compiler;
    private readonly string dotnet;
    private readonly string definitions;
    private readonly string runtime;

    public Toolchain()
    {
        root = FindRoot();
        string dotnetRoot = Path.GetFullPath(Path.Combine(Path.GetDirectoryName(typeof(object).Assembly.Location)!, "..", "..", ".."));
        dotnet = Path.Combine(dotnetRoot, OperatingSystem.IsWindows() ? "dotnet.exe" : "dotnet");
        compiler = Path.Combine(dotnetRoot, "sdk", SdkVersion, "Roslyn", "bincore", "csc.dll");
        definitions = Path.Combine(dotnetRoot, "packs", "Microsoft.NETCore.App.Ref", FrameworkVersion, "ref", "net10.0");
        runtime = Path.Combine(dotnetRoot, "shared", "Microsoft.NETCore.App", FrameworkVersion);

        using var manifest = JsonDocument.Parse(File.ReadAllBytes(Path.Combine(root, "dotnet-tools.json")));
        if (!manifest.RootElement.GetProperty("tools").TryGetProperty("dotnet-ilverify", out var tool) ||
            tool.GetProperty("version").GetString() != IlVerifyVersion || !File.Exists(dotnet))
            throw new AirException("AIR4001", "Pinned .NET host or ILVerify manifest is missing.");
    }

    public string FrameworkAssembly(string backend) => backend == "csharp"
        ? Path.Combine(definitions, "System.Runtime.dll")
        : Path.Combine(runtime, "System.Private.CoreLib.dll");

    public void Compile(string stage, IEnumerable<string>? dependencies = null)
    {
        string framework = FrameworkAssembly("csharp");
        if (!File.Exists(compiler) || !File.Exists(framework))
            throw new AirException("AIR4001", "Pinned Roslyn compiler or net10.0 reference pack is missing.");
        int status = Run(stage,
            [compiler, "-nologo", "-noconfig", "-nostdlib+", "-target:library", "-langversion:14.0",
             "-deterministic+", "-optimize+", "-debug-", "-reference:" + framework,
             .. (dependencies ?? []).Select(path => "-reference:" + path), "-out:module.dll", "generated.cs"]);
        if (status != 0)
            throw new AirException("AIR4001", "Pinned Roslyn compilation failed.");
    }

    public void VerifyIl(string assemblyPath, string backend, IEnumerable<string>? dependencies = null)
    {
        string framework = FrameworkAssembly(backend);
        if (!File.Exists(framework))
            throw new AirException("AIR4001", "Pinned ILVerify framework assembly is missing.");

        var references = backend == "csharp"
            ? new[] { "-r", framework, "-s", "System.Runtime" }
            : new[] { "-r", framework, "-s", "System.Private.CoreLib" };
        var dependenciesArguments = (dependencies ?? []).SelectMany(path => new[] { "-r", path });
        // A generated CIL module uses CoreLib, whereas the external assemblies use the System.Runtime facade.
        var facade = backend == "cil" && dependencies is not null
            ? new[] { "-r", Path.Combine(runtime, "System.Runtime.dll") } : [];
        int status = Run(root, ["tool", "run", "ilverify", "--", assemblyPath, .. references, .. facade, .. dependenciesArguments]);
        if (status != 0)
            throw new AirException("AIR4002", "ILVerify failed or was unavailable. Restore the pinned local .NET tool.");
    }

    private int Run(string workingDirectory, string[] args)
    {
        var start = new ProcessStartInfo(dotnet)
        {
            WorkingDirectory = workingDirectory,
            UseShellExecute = false,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            CreateNoWindow = true
        };
        start.Environment["DOTNET_CLI_HOME"] = Path.Combine(root, ".tooling", "dotnet");
        start.Environment["DOTNET_CLI_TELEMETRY_OPTOUT"] = "1";
        start.Environment["DOTNET_GENERATE_ASPNET_CERTIFICATE"] = "false";
        start.Environment["DOTNET_SKIP_FIRST_TIME_EXPERIENCE"] = "1";
        start.Environment["NUGET_PACKAGES"] = Path.Combine(root, ".tooling", "nuget", "packages");
        foreach (string argument in args)
            start.ArgumentList.Add(argument);
        try
        {
            using var process = Process.Start(start)
                ?? throw new AirException("AIR4001", "The pinned .NET tool could not start.");
            var stdout = process.StandardOutput.ReadToEndAsync();
            var stderr = process.StandardError.ReadToEndAsync();
            using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(30));
            try
            {
                process.WaitForExitAsync(timeout.Token).GetAwaiter().GetResult();
                Task.WhenAll(stdout, stderr).WaitAsync(timeout.Token).GetAwaiter().GetResult();
            }
            catch (OperationCanceledException)
            {
                if (!process.HasExited)
                    process.Kill(entireProcessTree: true);
                throw new AirException("AIR4001", "The pinned .NET tool exceeded its time limit.");
            }
            return process.ExitCode;
        }
        catch (System.ComponentModel.Win32Exception)
        {
            throw new AirException("AIR4001", "The pinned .NET tool could not start.");
        }
    }

    internal static string FindRoot()
    {
        for (var cursor = new DirectoryInfo(AppContext.BaseDirectory); cursor is not null; cursor = cursor.Parent)
            if (File.Exists(Path.Combine(cursor.FullName, "dotnet-tools.json")) &&
                File.Exists(Path.Combine(cursor.FullName, "global.json")))
                return cursor.FullName;
        throw new AirException("AIR4001", "Run the AIRSharp CLI built inside its project checkout.");
    }
}
