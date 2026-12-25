using System.IO.Compression;
using System.Security.Cryptography;
using System.Text.Json;
using static AIRSharp.ExternalApproval;

namespace AIRSharp;

internal sealed class LockedPackageFeed
{
    private sealed record Package(string Version, string Hash, string[] Dependencies);
    private readonly Dictionary<string, byte[]> archives;
    public string LockHash { get; }

    private LockedPackageFeed(string hash, Dictionary<string, byte[]> archives) =>
        (LockHash, this.archives) = (hash, archives);

    public static LockedPackageFeed Read(JsonElement element, string directory, List<ExternalAsset> assets)
    {
        var source = new JsonInput.Fields(element, "/lock");
        source.Require("file", "sha256", "root", "version", "feed");
        string file = ReadString(source, "file");
        string feed = ReadString(source, "feed");
        string root = ReadString(source, "root");
        string rootVersion = ReadString(source, "version");
        string hash = ReadString(source, "sha256");
        Require(file == "packages.lock.json" && SafeName(feed) && SafeName(root) && SafeName(rootVersion),
            "Invalid local package lock or feed name.");
        var content = Input.Read(Path.Combine(directory, file), "AIR3004");
        AirFormat.VerifyExpectedHash(content, hash, "/lock/sha256");
        using var document = JsonInput.ReadDocument(content);
        var rootFields = new JsonInput.Fields(document.RootElement, "/lock");
        rootFields.Require("version", "dependencies");
        Require(rootFields["version"].GetInt32() is 1 or 2, "Unsupported NuGet lock format.");
        var targets = new JsonInput.Fields(rootFields["dependencies"], "/lock/dependencies");
        targets.Require("net10.0");
        var packages = new Dictionary<string, Package>(StringComparer.OrdinalIgnoreCase);
        foreach (var property in targets["net10.0"].EnumerateObject())
        {
            var item = new JsonInput.Fields(property.Value, "/lock/packages/" + property.Name);
            bool direct = string.Equals(property.Name, root, StringComparison.OrdinalIgnoreCase);
            var required = new List<string> { "type", "resolved", "contentHash" };
            if (direct)
                required.Add("requested");
            if (item.Has("dependencies"))
                required.Add("dependencies");
            item.Require(required.ToArray());
            string version = ReadString(item, "resolved");
            Require(SafeName(property.Name) && SafeName(version) &&
                    ReadString(item, "type") == (direct ? "Direct" : "Transitive"), "Invalid locked package entry.");
            Require(!direct || version == rootVersion &&
                    (ReadString(item, "requested") == $"[{version}, {version}]" ||
                     ReadString(item, "requested") == $"[{version}]"), "Root package version is not exact.");
            var dependencies = item.Has("dependencies") ? item["dependencies"].EnumerateObject()
                .Select(pair => pair.Name).ToArray() : [];
            Require(packages.TryAdd(property.Name, new(version, ReadString(item, "contentHash"), dependencies)),
                "Duplicate package in dependency lock.");
        }
        Require(packages.Count is >= 1 and <= 32 && packages.ContainsKey(root), "Package lock is missing its approved root.");
        var reachable = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var pending = new Queue<string>([root]);
        while (pending.TryDequeue(out var name))
        {
            if (!reachable.Add(name))
                continue;
            Require(packages.ContainsKey(name), "A transitive dependency is missing from the NuGet lock.");
            foreach (var dependency in packages[name].Dependencies)
                pending.Enqueue(dependency);
        }
        Require(reachable.Count == packages.Count &&
                packages.Keys.ToHashSet(StringComparer.OrdinalIgnoreCase).SetEquals(assets.Select(asset => asset.Package!)),
            "The approved NuGet lock and managed asset closure differ.");

        var result = new Dictionary<string, byte[]>(StringComparer.OrdinalIgnoreCase);
        var feedFiles = Directory.EnumerateFiles(Path.Combine(directory, feed), "*.nupkg")
            .ToLookup(path => Path.GetFileName(path), StringComparer.OrdinalIgnoreCase);
        foreach (var (package, entry) in packages)
        {
            var matches = feedFiles[$"{package}.{entry.Version}.nupkg"].Take(2).ToArray();
            Require(matches.Length == 1, "A locked NuGet package is missing or ambiguous in the approved feed.");
            var bytes = ReadLimited(matches[0], 8_388_608);
            Require(Convert.ToBase64String(SHA512.HashData(bytes)) == entry.Hash, "NuGet package bytes differ from the locked package.");
            using var zip = new ZipArchive(new MemoryStream(bytes, writable: false));
            var selected = assets.Where(asset => string.Equals(asset.Package, package, StringComparison.OrdinalIgnoreCase))
                .Select(asset => "lib/net10.0/" + asset.File).ToHashSet(StringComparer.Ordinal);
            var managedFiles = zip.Entries.Where(file => file.FullName.StartsWith("lib/net10.0/", StringComparison.OrdinalIgnoreCase) &&
                file.FullName.EndsWith(".dll", StringComparison.OrdinalIgnoreCase)).Select(file => file.FullName).ToArray();
            Require(selected.SetEquals(managedFiles) && selected.Count == managedFiles.Length &&
                    !zip.Entries.Any(file => file.FullName.StartsWith("ref/", StringComparison.OrdinalIgnoreCase) ||
                                             file.FullName.StartsWith("runtimes/", StringComparison.OrdinalIgnoreCase)),
                "Package assets do not match the approved compile and runtime profile.");
            result.Add(package, bytes);
        }
        return new(hash, result);
    }

    public byte[] ReadAsset(ExternalAsset asset)
    {
        using var zip = new ZipArchive(new MemoryStream(archives[asset.Package!], writable: false));
        var file = zip.GetEntry("lib/net10.0/" + asset.File);
        Require(file is { Length: > 0 and <= 4_194_304 }, "Missing or oversized locked NuGet asset.");
        using var stream = file!.Open();
        var bytes = new byte[file.Length];
        stream.ReadExactly(bytes);
        Require(stream.ReadByte() == -1, "Locked package asset length does not match.");
        return bytes;
    }
}
