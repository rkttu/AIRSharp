namespace AIRSharp;

internal sealed record ModuleHashes(string RawSha256, string CanonicalSha256, Dictionary<string, string> Bodies);
internal sealed record CheckedInput(ApprovedModule Approved, ModuleHashes Hashes, string ContractRawSha256,
    string ContractCanonicalSha256, string ExpectedSha256);

internal static class Input
{
    public static (ValidatedModule Validated, ModuleHashes Hashes) Module(string path, ExternalApproval? external = null)
    {
        var bytes = Read(path, "AIR1001");
        var module = Validator.Validate(JsonInput.ReadModule(bytes, external is not null), external?.Methods);
        var hashes = new ModuleHashes(
            AirFormat.Hash(bytes), AirFormat.Hash(CanonicalJson.Module(module.Module)),
            module.Module.Functions.ToDictionary(f => f.Signature.Id, f => CanonicalJson.BodyHash(f.Body), StringComparer.Ordinal));
        return (module, hashes);
    }

    public static CheckedInput WithContract(string path, string contractPath, string? expected,
        ExternalApproval? external = null)
    {
        var (module, hashes) = Module(path, external);
        var bytes = Read(contractPath, "AIR3001");
        AirFormat.VerifyExpectedHash(bytes, expected, "/contract");
        ApprovedContract contract;
        try
        {
            contract = JsonInput.ReadContract(bytes);
        }
        catch (AirException exception) when (exception.ExitStatus == 2)
        {
            throw new AirException("AIR3002", "Approved contract is not a valid AIR 0.1 contract.", exception.Diagnostic.Path);
        }
        return new(Validator.Approve(module, contract), hashes, AirFormat.Hash(bytes),
            AirFormat.Hash(CanonicalJson.Contract(contract)), expected!);
    }

    public static byte[] Read(string path, string errorCode)
    {
        try { return JsonInput.ReadBounded(path); }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or ArgumentException)
        {
            throw new AirException(errorCode, "The requested input file could not be read.");
        }
    }
}
