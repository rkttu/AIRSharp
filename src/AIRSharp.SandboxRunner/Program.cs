using System.Reflection;
using System.Runtime.Loader;
using System.Security.Cryptography;
using System.Text.Json;

// This entrypoint runs inside scripts/run-isolated.sh with a single verified module and case.
if (!OperatingSystem.IsLinux() || args is not [var path, var method, var payload] ||
    path is not ("/work/module.dll" or "/work/reference") || Environment.GetEnvironmentVariable("AIRSHARP_SANDBOX") != "1")
    return 1;

try
{
    var status = File.ReadAllLines("/proc/self/status");
    if (!status.Any(line => line.StartsWith("Uid:", StringComparison.Ordinal) &&
            line.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries).Skip(1).All(uid => uid == "65534")) ||
        !status.Contains("NoNewPrivs:\t1") ||
        !status.Any(line => line.StartsWith("CapEff:", StringComparison.Ordinal) && line[7..].Trim().All(c => c == '0')))
        return 1;

    using var document = JsonDocument.Parse(Convert.FromBase64String(payload));
    var data = document.RootElement;
    string? approval = Environment.GetEnvironmentVariable("AIRSHARP_ASSET_HASH");
    var context = string.IsNullOrEmpty(approval) ? null : new ApprovedLoadContext(approval);
    bool reference = path == "/work/reference";
    if (reference && context is null)
        return 1;
    var arguments = reference ? data.GetProperty("arguments") : data;
    var values = arguments.EnumerateArray().Select(element => element.ValueKind switch
    {
        JsonValueKind.True or JsonValueKind.False => (object)element.GetBoolean(),
        JsonValueKind.Number => element.GetInt32(),
        _ => throw new JsonException("Invalid case argument.")
    }).ToArray();

    var assembly = reference
        ? context!.LoadApproved(data.GetProperty("assembly").GetString()!)
        : (context ?? AssemblyLoadContext.Default).LoadFromAssemblyPath(path);
    string typeName = reference ? data.GetProperty("type").GetString()! : "AIRSharp.Generated.AirExports";
    var exports = assembly.GetType(typeName, throwOnError: true)!;
    var export = exports.GetMethod(method, BindingFlags.Public | BindingFlags.Static | BindingFlags.DeclaredOnly,
        binder: null, types: values.Select(value => value.GetType()).ToArray(), modifiers: null);
    if (export is null)
        return 1;

    object? value;
    try
    {
        value = export.Invoke(null, values);
    }
    catch (TargetInvocationException exception) when (exception.InnerException is OverflowException)
    {
        Report(new { failure = "overflow" }, context);
        return 0;
    }

    if (value is not (int or bool))
        return 1;
    Report(new { value }, context);
    return 0;
}
catch (Exception error) when (error is IOException or JsonException or InvalidOperationException or
                              BadImageFormatException or FormatException or TargetInvocationException or TypeLoadException)
{
    return 1;
}

static void Report(object result, ApprovedLoadContext? context) =>
    Console.WriteLine(JsonSerializer.Serialize(context is null ? result : new { result, loadedAssets = context.Loaded }));

sealed class ApprovedLoadContext : AssemblyLoadContext
{
    private readonly Dictionary<string, string> approved;
    public Dictionary<string, string> Loaded { get; } = new(StringComparer.Ordinal);

    public ApprovedLoadContext(string expected)
    {
        byte[] manifest = File.ReadAllBytes("/assets/assets.json");
        if (Hash(manifest) != expected)
            throw new InvalidOperationException("Dependency manifest hash mismatch.");
        approved = JsonSerializer.Deserialize<Dictionary<string, string>>(manifest)!;
    }

    public Assembly LoadApproved(string name)
    {
        string file = name + ".dll";
        if (file != Path.GetFileName(file) || !approved.TryGetValue(file, out string? expected))
            throw new FileLoadException("Assembly is outside the approved dependency closure.");
        byte[] bytes = File.ReadAllBytes(Path.Combine("/assets", file));
        if (Hash(bytes) != expected)
            throw new FileLoadException("Assembly bytes differ from the approved dependency.");
        using var image = new MemoryStream(bytes, writable: false);
        var assembly = LoadFromStream(image);
        Loaded.Add(file, expected);
        return assembly;
    }

    protected override Assembly? Load(AssemblyName name) => name.Name is "System.Runtime" or "System.Private.CoreLib"
        ? null : LoadApproved(name.Name!);

    protected override IntPtr LoadUnmanagedDll(string unmanagedDllName) =>
        throw new DllNotFoundException("Native library loading is forbidden.");

    private static string Hash(byte[] bytes) => Convert.ToHexStringLower(SHA256.HashData(bytes));
}
