using System.Text.Json;
using Wasmtime;

if (!OperatingSystem.IsLinux() || !Environment.Is64BitProcess || args is not ["/work/module.wasm", "/work/request.json"] ||
    Environment.GetEnvironmentVariable("AIRSHARP_WASM_SANDBOX") != "1")
    return 1;

try
{
    var status = File.ReadAllLines("/proc/self/status");
    if (!status.Any(line => line.StartsWith("Uid:", StringComparison.Ordinal) &&
            line.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries).Skip(1).All(uid => uid == "65534")) ||
        !status.Contains("NoNewPrivs:\t1") ||
        !status.Any(line => line.StartsWith("CapEff:", StringComparison.Ordinal) && line[7..].Trim().All(c => c == '0')))
        return 1;

    var bytes = File.ReadAllBytes(args[0]);
    if (bytes.Length > 1_048_576 || !HasCoreProfile(bytes) || new FileInfo(args[1]).Length > 4_194_304)
        return 2;

    using var request = JsonDocument.Parse(File.ReadAllBytes(args[1]));
    var expected = request.RootElement.GetProperty("exports").EnumerateArray()
        .ToDictionary(export => export.GetProperty("name").GetString()!, StringComparer.Ordinal);
    using var config = new Config().WithFuelConsumption(true).WithParallelCompilation(false);
    using var engine = new Engine(config);
    if (Module.Validate(engine, bytes) is not null)
        return 2;
    using var module = Module.FromBytes(engine, "air", bytes);
    if (module.Imports.Count != 0 || module.Exports.Count != expected.Count)
        return 2;
    foreach (var export in module.Exports)
    {
        if (export is not FunctionExport function || !expected.TryGetValue(export.Name, out var shape) ||
            function.Parameters.Count != shape.GetProperty("parameters").GetArrayLength() ||
            function.Results.Count != 1 || function.Results[0] != ValueKind.Int32 ||
            function.Parameters.Any(kind => kind != ValueKind.Int32))
            return 2;
    }

    using var linker = new Linker(engine);
    var results = new List<object>();
    var cases = request.RootElement.GetProperty("cases");
    if (cases.GetArrayLength() > 4096)
        return 2;
    foreach (var sample in cases.EnumerateArray())
    {
        string name = sample.GetProperty("name").GetString()!;
        var shape = expected[name];
        var types = shape.GetProperty("parameters");
        var arguments = sample.GetProperty("arguments");
        if (arguments.GetArrayLength() != types.GetArrayLength())
            return 2;
        var values = new ValueBox[arguments.GetArrayLength()];
        for (int index = 0; index < values.Length; index++)
            values[index] = types[index].GetString() == "bool"
                ? (arguments[index].GetBoolean() ? 1 : 0)
                : arguments[index].GetInt32();
        using var store = new Store(engine) { Fuel = 1_000_000 };
        var instance = linker.Instantiate(store, module);
        var target = instance.GetFunction(name);
        if (target is null)
            return 2;
        try
        {
            if (target.Invoke(values) is not int result)
                return 2;
            bool boolean = shape.GetProperty("returns").GetString() == "bool";
            if (boolean && result is not (0 or 1))
                return 2;
            results.Add(new { value = boolean ? (object)(result == 1) : result });
        }
        catch (TrapException trap) when (trap.Type == TrapCode.Unreachable &&
                                         shape.GetProperty("overflow").GetBoolean())
        {
            results.Add(new { failure = "overflow" });
        }
    }

    Console.WriteLine(JsonSerializer.Serialize(new { status = "ok", results }));
    return 0;
}
catch (Exception error) when (error is IOException or JsonException or InvalidOperationException or WasmtimeException)
{
    return 1;
}

static bool HasCoreProfile(ReadOnlySpan<byte> bytes)
{
    if (!bytes.StartsWith(new byte[] { 0, 0x61, 0x73, 0x6d, 1, 0, 0, 0 }))
        return false;
    bytes = bytes[8..];
    foreach (byte section in new byte[] { 1, 3, 7, 10 })
    {
        if (bytes.IsEmpty || bytes[0] != section)
            return false;
        bytes = bytes[1..];
        int shift = 0;
        long size = 0;
        byte current;
        do
        {
            if (bytes.IsEmpty || shift > 28)
                return false;
            current = bytes[0];
            size |= (long)(current & 0x7f) << shift;
            shift += 7;
            bytes = bytes[1..];
        } while ((current & 0x80) != 0);
        if (size > bytes.Length)
            return false;
        bytes = bytes[(int)size..];
    }
    return bytes.IsEmpty;
}
