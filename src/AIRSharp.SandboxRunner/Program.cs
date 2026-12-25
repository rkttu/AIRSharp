using System.Reflection;
using System.Runtime.Loader;
using System.Text.Json;

// This entrypoint runs inside scripts/run-isolated.sh with a single verified module and case.
if (!OperatingSystem.IsLinux() || args is not [var path, var method, var payload] ||
    path != "/work/module.dll" || Environment.GetEnvironmentVariable("AIRSHARP_SANDBOX") != "1")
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
    var values = document.RootElement.EnumerateArray().Select(element => element.ValueKind switch
    {
        JsonValueKind.True or JsonValueKind.False => (object)element.GetBoolean(),
        JsonValueKind.Number => element.GetInt32(),
        _ => throw new JsonException("Invalid case argument.")
    }).ToArray();

    var assembly = AssemblyLoadContext.Default.LoadFromAssemblyPath(path);
    var exports = assembly.GetType("AIRSharp.Generated.AirExports", throwOnError: true)!;
    var export = exports.GetMethod(method, BindingFlags.Public | BindingFlags.Static | BindingFlags.DeclaredOnly);
    if (export is null || !export.GetParameters().Select(parameter => parameter.ParameterType)
            .SequenceEqual(values.Select(value => value.GetType())))
        return 1;

    object? value;
    try
    {
        value = export.Invoke(null, values);
    }
    catch (TargetInvocationException exception) when (exception.InnerException is OverflowException)
    {
        Console.WriteLine("""{"failure":"overflow"}""");
        return 0;
    }

    if (value is not (int or bool))
        return 1;
    Console.WriteLine(JsonSerializer.Serialize(new { value }));
    return 0;
}
catch (Exception error) when (error is IOException or JsonException or InvalidOperationException or
                              BadImageFormatException or FormatException or TargetInvocationException or TypeLoadException)
{
    return 1;
}
