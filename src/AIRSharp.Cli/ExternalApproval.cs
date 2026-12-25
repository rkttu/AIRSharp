using System.Collections.Immutable;
using System.Reflection;
using System.Text.Json;

namespace AIRSharp;

internal sealed record ExternalAsset(string Name, string File, string Version, string Culture, string PublicKeyToken,
    string Sha256, string? Package);

internal sealed class ExternalApproval
{
    public string Sha256 { get; }
    public string Source { get; }
    public string? LockSha256 { get; }
    public ImmutableDictionary<(string Reference, string Api), ExternalMethod> Methods { get; }
    public IReadOnlyList<ExternalAsset> Assets { get; }
    public IReadOnlyDictionary<string, byte[]> Images { get; }
    public IReadOnlyList<AssemblyName> Identities { get; }

    private ExternalApproval(string hash, string source, string? lockHash,
        ImmutableDictionary<(string, string), ExternalMethod> methods, List<ExternalAsset> assets,
        Dictionary<string, byte[]> images, List<AssemblyName> identities)
    {
        (Sha256, Source, LockSha256, Methods, Assets, Images, Identities) =
            (hash, source, lockHash, methods, assets, images, identities);
    }

    public static ExternalApproval Read(string manifest, string expected, string assetDirectory)
    {
        var bytes = Input.Read(manifest, "AIR3001");
        AirFormat.VerifyExpectedHash(bytes, expected, "/externalApproval");
        try
        {
            using var json = JsonInput.ReadDocument(bytes);
            var root = new JsonInput.Fields(json.RootElement, "");
            string source = ReadString(root, "source");
            Require(source is "nuget" or "dll", "Unknown dependency source.");
            root.Require(source == "nuget"
                ? ["schemaVersion", "tfm", "rid", "source", "lock", "assets", "apis"]
                : ["schemaVersion", "tfm", "rid", "source", "assets", "apis"]);
            Require(ReadString(root, "schemaVersion") == "0.2" && ReadString(root, "tfm") == "net10.0" &&
                    ReadString(root, "rid") == "linux-x64", "Unsupported dependency manifest profile.");

            var assets = new List<ExternalAsset>();
            foreach (var (element, path) in JsonInput.Array(root["assets"], "/assets", 1, 32))
            {
                var item = new JsonInput.Fields(element, path);
                item.Require(source == "nuget" ? ["name", "version", "culture", "publicKeyToken", "sha256", "package"]
                    : ["name", "version", "culture", "publicKeyToken", "sha256"]);
                string name = ReadString(item, "name");
                Require(SafeName(name) && !name.StartsWith("System.", StringComparison.OrdinalIgnoreCase) &&
                        !name.StartsWith("AIRSharp.", StringComparison.OrdinalIgnoreCase) &&
                        !name.Equals("module", StringComparison.OrdinalIgnoreCase) &&
                        !name.Equals("mscorlib", StringComparison.OrdinalIgnoreCase) &&
                        !name.Equals("netstandard", StringComparison.OrdinalIgnoreCase),
                    "Reserved or invalid assembly name.");
                assets.Add(new(name, name + ".dll", ReadString(item, "version"), ReadString(item, "culture"),
                    ReadString(item, "publicKeyToken"), ReadString(item, "sha256"),
                    source == "nuget" ? ReadString(item, "package") : null));
            }
            Require(assets.Select(item => item.Name).Distinct(StringComparer.OrdinalIgnoreCase).Count() == assets.Count,
                "Dependency assembly names collide.");

            var methods = ImmutableDictionary.CreateBuilder<(string Reference, string Api), ExternalMethod>();
            foreach (var (element, path) in JsonInput.Array(root["apis"], "/apis", 1, 128))
            {
                var item = new JsonInput.Fields(element, path);
                item.Require("reference", "api", "assembly", "type", "member", "parameters", "returns", "effects", "failures");
                string reference = JsonInput.Identifier(item["reference"], path + "/reference");
                string api = JsonInput.Identifier(item["api"], path + "/api");
                string type = ReadString(item, "type");
                string member = ReadString(item, "member");
                string assembly = ReadString(item, "assembly");
                Require(type.Contains('.') && type.Split('.').All(Identifier) && Identifier(member) &&
                        assets.Any(asset => asset.Name == assembly), "Invalid external metadata name or missing assembly.");
                Require(item["effects"].ValueKind == JsonValueKind.Array && item["effects"].GetArrayLength() == 0,
                    "External effects must be empty.");
                var parameters = JsonInput.Array(item["parameters"], path + "/parameters", 0, AirFormat.MaxParameters)
                    .Select(value => JsonInput.ReadType(value.Element, value.Path)).ToImmutableArray();
                var failures = JsonInput.Array(item["failures"], path + "/failures", 0, 1).ToArray();
                Require(failures.Length == 0 || JsonInput.String(failures[0].Element, failures[0].Path) == "overflow",
                    "Unsupported external failure.");
                Require(methods.TryAdd((reference, api), new(assembly, type, member, parameters,
                    JsonInput.ReadType(item["returns"], path + "/returns"), failures.Length == 1)), "Duplicate external API alias.");
            }
            Require(methods.GroupBy(pair => pair.Key.Reference).All(group =>
                    group.Select(pair => pair.Value.Assembly).Distinct(StringComparer.Ordinal).Count() == 1),
                "Each reference alias must resolve to one approved assembly.");

            var feed = source == "nuget" ? LockedPackageFeed.Read(root["lock"], assetDirectory, assets) : null;
            var images = new Dictionary<string, byte[]>(StringComparer.Ordinal);
            var identities = new List<AssemblyName>();
            foreach (var asset in assets)
            {
                var image = feed is null ? ReadLimited(Path.Combine(assetDirectory, asset.File), 4_194_304)
                    : feed.ReadAsset(asset);
                AirFormat.VerifyExpectedHash(image, asset.Sha256, "/assets/" + asset.File);
                var identity = ManagedMetadata.Identity(image);
                Require(identity.Name == asset.Name && identity.Version?.ToString() == asset.Version &&
                        (identity.CultureName ?? "") == asset.Culture &&
                        Convert.ToHexStringLower(identity.GetPublicKeyToken() ?? []) == asset.PublicKeyToken &&
                        identity.ContentType == AssemblyContentType.Default &&
                        !identity.Flags.HasFlag(AssemblyNameFlags.Retargetable), "Assembly identity differs from the approved identity.");
                identities.Add(identity);
                images.Add(asset.Name, image);
            }
            return new(expected, source, feed?.LockHash, methods.ToImmutable(), assets, images, identities);
        }
        catch (AirException error) when (error.ExitStatus == 2)
        {
            throw Fault("Malformed approved external manifest.", error.Diagnostic.Path);
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or ArgumentException or
                                      BadImageFormatException or InvalidOperationException or JsonException)
        {
            throw Fault("Dependency input is missing, malformed, or ambiguous.");
        }
    }

    public string[] Stage(string directory)
    {
        Directory.CreateDirectory(directory);
        foreach (var asset in Assets)
            File.WriteAllBytes(Path.Combine(directory, asset.File), Images[asset.Name]);
        File.WriteAllBytes(Path.Combine(directory, "assets.json"), JsonSerializer.SerializeToUtf8Bytes(
            Assets.ToDictionary(asset => asset.File, asset => asset.Sha256, StringComparer.Ordinal)));
        return Assets.Select(asset => Path.Combine(directory, asset.File)).ToArray();
    }

    internal static byte[] ReadLimited(string path, int limit)
    {
        using var stream = File.OpenRead(path);
        Require(stream.Length is > 0 && stream.Length <= limit, "Dependency byte limit exceeded.");
        var bytes = new byte[stream.Length];
        stream.ReadExactly(bytes);
        Require(stream.ReadByte() == -1, "Dependency length changed while reading.");
        return bytes;
    }

    internal static string ReadString(JsonInput.Fields item, string name) => JsonInput.String(item[name], "/" + name);

    internal static bool SafeName(string value) => value is { Length: >= 1 and <= 96 } &&
        char.IsAsciiLetterOrDigit(value[0]) && value.All(c => char.IsAsciiLetterOrDigit(c) || c is '.' or '_' or '-');

    private static bool Identifier(string value) => value is { Length: >= 1 and <= 80 } &&
        (char.IsAsciiLetter(value[0]) || value[0] == '_') && value.All(c => char.IsAsciiLetterOrDigit(c) || c == '_');

    internal static void Require(bool condition, string message)
    {
        if (!condition)
            throw Fault(message);
    }

    private static AirException Fault(string message, string path = "/externalApproval") => new("AIR3004", message, path);
}
