using System.Collections.Immutable;
using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;
using System.Text.Json;
using AIRSharp;

if (args is ["pe", var assemblyPath, ..] && args.Length <= 3)
{
    string export = args.Length == 3 ? args[2] : "OrderTotal";
    using var pe = new PEReader(File.OpenRead(assemblyPath));
    var md = pe.GetMetadataReader();
    var definition = md.MethodDefinitions.Select(md.GetMethodDefinition)
        .Single(m => md.GetString(m.Name) == export);
    byte[] il = pe.GetMethodBody(definition.RelativeVirtualAddress).GetILBytes()!;
    Console.WriteLine(JsonSerializer.Serialize(new
    {
        mvid = md.GetGuid(md.GetModuleDefinition().Mvid),
        methodHash = AirFormat.Hash(il),
        methodHex = Convert.ToHexStringLower(il),
        methodBytes = il.Length,
        coffTimestamp = pe.PEHeaders.CoffHeader.TimeDateStamp
    }));
    return 0;
}

if (args is ["lower", var path, var contractFile])
{
    var original = JsonInput.ReadModule(File.ReadAllBytes(path));
    var contractData = JsonInput.ReadContract(File.ReadAllBytes(contractFile));
    var inputModule = Validator.Approve(Validator.Validate(original), contractData);
    var lowered = original with { Functions = CanonicalLowering.Lower(inputModule) };
    var approvedLowered = Validator.Approve(Validator.Validate(lowered), contractData);
    var reapplied = lowered with { Functions = CanonicalLowering.Lower(approvedLowered) };
    byte[] first = CanonicalJson.Module(lowered);
    bool idempotent = first.AsSpan().SequenceEqual(CanonicalJson.Module(reapplied));
    Console.WriteLine(JsonSerializer.Serialize(new { loweredSha256 = AirFormat.Hash(first), idempotent }));
    return idempotent ? 0 : 1;
}

if (args is not ["interpret", var candidate, var contract, var cases, var canonicalPath])
    return 2;

var input = JsonInput.ReadModule(File.ReadAllBytes(candidate));
var approved = Validator.Approve(Validator.Validate(input), JsonInput.ReadContract(File.ReadAllBytes(contract)));
var canonical = CanonicalJson.Module(approved.Validated.Module);
File.WriteAllBytes(canonicalPath, canonical);
var second = CanonicalJson.Module(Validator.Validate(JsonInput.ReadModule(canonical)).Module);
using var corpus = JsonDocument.Parse(File.ReadAllBytes(cases));
var results = new List<object>();
foreach (var sample in corpus.RootElement.EnumerateArray())
{
    var arguments = sample.GetProperty("arguments").EnumerateArray().Select(v => v.ValueKind == JsonValueKind.Number
        ? AirValue.From(v.GetInt32()) : AirValue.From(v.GetBoolean())).ToImmutableArray();
    try
    {
        var result = Interpreter.Run(approved.Validated, sample.GetProperty("function").GetString()!, arguments);
        results.Add(result.Value is { } value ? new { value = value.Integer } : (object)new { failure = result.Failure });
    }
    catch (AirException error)
    {
        results.Add(new { harnessFailure = error.Diagnostic.Code });
    }
}
Console.WriteLine(JsonSerializer.Serialize(new { idempotent = canonical.AsSpan().SequenceEqual(second), results }));
return 0;
