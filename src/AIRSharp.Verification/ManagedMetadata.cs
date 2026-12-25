using System.Reflection;
using System.Reflection.Metadata;
using System.Reflection.Metadata.Ecma335;
using System.Reflection.PortableExecutable;

namespace AIRSharp;

public sealed record ManagedMethod(string Assembly, string Type, string Member, string Signature)
{
    public static ManagedMethod Of(ExternalMethod method) => new(method.Assembly, method.Type, method.Member,
        Code(method.Returns) + string.Concat(method.Parameters.Select(Code)));

    private static string Code(AirType type) => type == AirType.I32 ? "i" : "b";
}

public sealed record ExternalCallEvidence(string Export, ManagedMethod Target);

public static class ManagedMetadata
{
    private static readonly HashSet<string> MetadataAttributes = new(StringComparer.Ordinal)
    {
        "System.Runtime.CompilerServices.CompilationRelaxationsAttribute",
        "System.Runtime.CompilerServices.RuntimeCompatibilityAttribute",
        "System.Runtime.CompilerServices.RefSafetyRulesAttribute",
        "System.Diagnostics.DebuggableAttribute",
        "System.Runtime.Versioning.TargetFrameworkAttribute",
        "System.Reflection.AssemblyCompanyAttribute",
        "System.Reflection.AssemblyConfigurationAttribute",
        "System.Reflection.AssemblyDescriptionAttribute",
        "System.Reflection.AssemblyFileVersionAttribute",
        "System.Reflection.AssemblyInformationalVersionAttribute",
        "System.Reflection.AssemblyProductAttribute",
        "System.Reflection.AssemblyTitleAttribute"
    };

    public static void VerifyLibraries(IReadOnlyDictionary<string, byte[]> images, AssemblyName framework,
        IEnumerable<ExternalMethod> approvedApis)
    {
        try
        {
            var identities = images.Values.Select(Identity).Append(framework).ToArray();
            var graph = new Dictionary<ManagedMethod, MethodPolicy>();
            foreach (var (assembly, bytes) in images)
                ReadLibrary(assembly, bytes, identities, graph);

            foreach (var api in approvedApis)
                Require(graph.TryGetValue(ManagedMethod.Of(api), out var entry) && entry.Public,
                    "Approved API is missing or is not publicly callable with that exact signature.");

            // Missing targets and recursive external call graphs both fail this dependency-first traversal.
            var pending = graph.ToDictionary(pair => pair.Key, pair => pair.Value.Calls.Distinct().ToHashSet());
            var callers = new Dictionary<ManagedMethod, List<ManagedMethod>>();
            foreach (var (caller, targets) in pending)
                foreach (var target in targets)
                {
                    Require(graph.ContainsKey(target), "External IL calls outside the approved managed closure.");
                    if (!callers.TryGetValue(target, out var dependents))
                        callers.Add(target, dependents = []);
                    dependents.Add(caller);
                }
            var leaves = new Queue<ManagedMethod>(pending.Where(pair => pair.Value.Count == 0).Select(pair => pair.Key));
            int visited = 0;
            while (leaves.TryDequeue(out var leaf))
            {
                visited++;
                if (callers.TryGetValue(leaf, out var dependents))
                    foreach (var dependent in dependents)
                    {
                        graph[dependent].MayOverflow |= graph[leaf].MayOverflow;
                        if (pending[dependent].Remove(leaf) && pending[dependent].Count == 0)
                            leaves.Enqueue(dependent);
                    }
            }
            Require(visited == graph.Count, "Recursive external IL is unsupported.");
            foreach (var api in approvedApis)
                Require(api.AllowsOverflow || !graph[ManagedMethod.Of(api)].MayOverflow,
                    "Approved API can produce an unapproved failure (overflow).");
        }
        catch (Exception error) when (error is BadImageFormatException or ArgumentException or InvalidOperationException)
        {
            throw Fault("Malformed or ambiguous managed dependency metadata.");
        }
    }

    public static AssemblyName Identity(byte[] bytes)
    {
        using var pe = Open(bytes);
        return pe.GetMetadataReader().GetAssemblyDefinition().GetAssemblyName();
    }

    internal static Dictionary<AssemblyReferenceHandle, string> ReadReferences(MetadataReader reader,
        IEnumerable<AssemblyName> identities)
    {
        var names = identities.ToDictionary(name => name.Name!, StringComparer.Ordinal);
        var references = new Dictionary<AssemblyReferenceHandle, string>();
        var seen = new HashSet<string>(StringComparer.Ordinal);
        foreach (var handle in reader.AssemblyReferences)
        {
            var info = reader.GetAssemblyReference(handle);
            string name = reader.GetString(info.Name);
            bool fullKey = info.Flags.HasFlag(AssemblyFlags.PublicKey);
            Require(names.TryGetValue(name, out var expected) && seen.Add(name) &&
                    info.Version == expected.Version && reader.GetString(info.Culture) == (expected.CultureName ?? "") &&
                    (info.Flags & ~AssemblyFlags.PublicKey) == 0 &&
                    reader.GetBlobBytes(info.PublicKeyOrToken).SequenceEqual(
                        (fullKey ? expected.GetPublicKey() : expected.GetPublicKeyToken()) ?? []),
                $"Assembly reference '{name}' is missing, duplicated, or differs from its pinned identity.");
            references.Add(handle, name);
        }
        return references;
    }

    internal static ManagedMethod Member(MetadataReader reader, MemberReferenceHandle handle,
        Dictionary<AssemblyReferenceHandle, string> references)
    {
        var member = reader.GetMemberReference(handle);
        Require(member.Parent.Kind == HandleKind.TypeReference, "Unsupported external member parent.");
        var type = reader.GetTypeReference((TypeReferenceHandle)member.Parent);
        Require(type.ResolutionScope.Kind == HandleKind.AssemblyReference, "Unsupported external member target.");
        string assembly = references[(AssemblyReferenceHandle)type.ResolutionScope];
        return new(assembly, FullName(reader, type.Namespace, type.Name), reader.GetString(member.Name),
            Signature(reader.GetBlobReader(member.Signature)));
    }

    private sealed record MethodPolicy(bool Public)
    {
        public List<ManagedMethod> Calls { get; } = [];
        public bool MayOverflow { get; set; }
    }

    private static void ReadLibrary(string assembly, byte[] image, AssemblyName[] identities,
        Dictionary<ManagedMethod, MethodPolicy> graph)
    {
        using var pe = Open(image);
        var reader = pe.GetMetadataReader();
        Require(reader.IsAssembly && reader.FieldDefinitions.Count == 0 && reader.AssemblyFiles.Count == 0 &&
                reader.ExportedTypes.Count == 0 && reader.ManifestResources.Count == 0 &&
                reader.GetTableRowCount(TableIndex.ModuleRef) == 0 && reader.GetTableRowCount(TableIndex.ImplMap) == 0 &&
                reader.GetTableRowCount(TableIndex.MethodImpl) == 0 && reader.GetTableRowCount(TableIndex.DeclSecurity) == 0 &&
                reader.MethodDefinitions.Count <= 1024,
            "Dependency uses unsupported fields, resources, native references, or metadata.");
        var references = ReadReferences(reader, identities);
        foreach (var handle in reader.CustomAttributes)
        {
            var attribute = reader.GetCustomAttribute(handle);
            Require(attribute.Parent.Kind is HandleKind.AssemblyDefinition or HandleKind.ModuleDefinition &&
                    attribute.Constructor.Kind == HandleKind.MemberReference, "Dependency attribute is not allowed.");
            var member = reader.GetMemberReference((MemberReferenceHandle)attribute.Constructor);
            Require(member.Parent.Kind == HandleKind.TypeReference && reader.GetString(member.Name) == ".ctor",
                "Invalid dependency attribute constructor.");
            var type = reader.GetTypeReference((TypeReferenceHandle)member.Parent);
            Require(type.ResolutionScope.Kind == HandleKind.AssemblyReference &&
                    references[(AssemblyReferenceHandle)type.ResolutionScope] == "System.Runtime" &&
                    MetadataAttributes.Contains(FullName(reader, type.Namespace, type.Name)),
                "Dependency attribute is not on the framework metadata allowlist.");
        }
        var definitions = new Dictionary<MethodDefinitionHandle, ManagedMethod>();

        foreach (var handle in reader.TypeDefinitions)
        {
            var type = reader.GetTypeDefinition(handle);
            string name = reader.GetString(type.Name);
            if (name == "<Module>")
            {
                Require(type.GetMethods().Count == 0, "A module initializer is forbidden.");
                continue;
            }

            const TypeAttributes allowed = TypeAttributes.Public | TypeAttributes.Abstract | TypeAttributes.Sealed |
                                           TypeAttributes.BeforeFieldInit;
            Require((type.Attributes & ~allowed) == 0 &&
                    (type.Attributes & (TypeAttributes.Abstract | TypeAttributes.Sealed)) ==
                    (TypeAttributes.Abstract | TypeAttributes.Sealed) && type.GetGenericParameters().Count == 0 &&
                    type.GetInterfaceImplementations().Count == 0 && type.GetProperties().Count == 0 &&
                    type.GetEvents().Count == 0 && type.GetCustomAttributes().Count == 0 &&
                    IsFrameworkObject(reader, type.BaseType, references), "Only plain static dependency types are allowed.");
            foreach (var methodHandle in type.GetMethods())
            {
                var method = reader.GetMethodDefinition(methodHandle);
                const MethodAttributes methodFlags = MethodAttributes.MemberAccessMask | MethodAttributes.Static |
                                                     MethodAttributes.HideBySig;
                Require((method.Attributes & ~methodFlags) == 0 && method.Attributes.HasFlag(MethodAttributes.Static) &&
                        method.ImplAttributes == (MethodImplAttributes.IL | MethodImplAttributes.Managed) &&
                        method.RelativeVirtualAddress != 0 && method.GetGenericParameters().Count == 0 &&
                        method.GetCustomAttributes().Count == 0 &&
                        method.GetParameters().All(p => reader.GetParameter(p).GetCustomAttributes().Count == 0),
                    "Dependency method uses unsupported flags, native code, initialization, or attributes.");
                var key = new ManagedMethod(assembly, FullName(reader, type.Namespace, type.Name),
                    reader.GetString(method.Name), Signature(reader.GetBlobReader(method.Signature)));
                definitions.Add(methodHandle, key);
                bool isPublic = type.Attributes.HasFlag(TypeAttributes.Public) &&
                                (method.Attributes & MethodAttributes.MemberAccessMask) == MethodAttributes.Public;
                graph.Add(key, new(isPublic));
            }
        }

        foreach (var (handle, key) in definitions)
        {
            var body = pe.GetMethodBody(reader.GetMethodDefinition(handle).RelativeVirtualAddress);
            Require(body.GetILReader().Length <= 32_768, "Dependency method body exceeds its byte limit.");
            if (!body.LocalSignature.IsNil)
            {
                var local = reader.GetBlobReader(reader.GetStandaloneSignature(body.LocalSignature).Signature);
                Require(local.ReadByte() == 7, "Invalid local signature.");
                int count = local.ReadCompressedInteger();
                Require(count is >= 0 and <= 256, "Unsupported dependency local count.");
                for (int i = 0; i < count; i++)
                    _ = Primitive(local.ReadSignatureTypeCode());
                Require(local.RemainingBytes == 0, "Unsupported dependency local signature.");
            }
            try
            {
                graph[key].MayOverflow = AssemblyVerifier.VerifyBody(body, target =>
                {
                    if (target.Kind == HandleKind.MethodDefinition &&
                        definitions.TryGetValue((MethodDefinitionHandle)target, out var localTarget))
                        graph[key].Calls.Add(localTarget);
                    else if (target.Kind == HandleKind.MemberReference)
                        graph[key].Calls.Add(Member(reader, (MemberReferenceHandle)target, references));
                    else
                        throw Fault("Dependency contains a forbidden call.");
                });
            }
            catch (AirException error) when (error.Diagnostic.Code == "AIR4002")
            {
                throw Fault("Dependency contains forbidden effects or IL. " + error.Message);
            }
        }
    }

    private static bool IsFrameworkObject(MetadataReader reader, EntityHandle handle,
        Dictionary<AssemblyReferenceHandle, string> references)
    {
        if (handle.Kind != HandleKind.TypeReference)
            return false;
        var type = reader.GetTypeReference((TypeReferenceHandle)handle);
        return reader.GetString(type.Namespace) == "System" && reader.GetString(type.Name) == "Object" &&
               type.ResolutionScope.Kind == HandleKind.AssemblyReference &&
               references[(AssemblyReferenceHandle)type.ResolutionScope] == "System.Runtime";
    }

    private static PEReader Open(byte[] bytes)
    {
        var pe = new PEReader(new MemoryStream(bytes, writable: false));
        var header = pe.PEHeaders.CorHeader;
        if (pe.HasMetadata && header is not null && header.Flags.HasFlag(CorFlags.ILOnly) &&
            (header.Flags & (CorFlags.NativeEntryPoint | CorFlags.Requires32Bit)) == 0 &&
            header.EntryPointTokenOrRelativeVirtualAddress == 0 && header.ManagedNativeHeaderDirectory.Size == 0)
            return pe;
        pe.Dispose();
        throw Fault("Dependency is not a managed IL library.");
    }

    private static string Signature(BlobReader blob)
    {
        Require(blob.ReadSignatureHeader().RawValue == 0, "Only non-generic static managed signatures are supported.");
        int count = blob.ReadCompressedInteger();
        Require(count is >= 0 and <= AirFormat.MaxParameters, "External parameter count is unsupported.");
        var signature = new char[count + 1];
        for (int i = 0; i < signature.Length; i++)
            signature[i] = Primitive(blob.ReadSignatureTypeCode());
        Require(blob.RemainingBytes == 0, "Unsupported external signature metadata.");
        return new string(signature);
    }

    private static char Primitive(SignatureTypeCode type) => type switch
    {
        SignatureTypeCode.Int32 => 'i',
        SignatureTypeCode.Boolean => 'b',
        _ => throw Fault("Only i32 and bool are supported in external IL.")
    };

    private static string FullName(MetadataReader reader, StringHandle ns, StringHandle name) =>
        reader.GetString(ns) + "." + reader.GetString(name);

    private static void Require(bool condition, string message)
    {
        if (!condition)
            throw Fault(message);
    }

    private static AirException Fault(string message) => new("AIR3005", message, "/externalPolicy");
}
