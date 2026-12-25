using System.Reflection;
using System.Reflection.Metadata;
using System.Reflection.Metadata.Ecma335;
using System.Reflection.PortableExecutable;
using System.Security.Cryptography;

namespace AIRSharp;

internal sealed class CilImage
{
    private readonly MetadataBuilder metadata = new();
    private readonly BlobBuilder il = new();
    private readonly MethodBodyStreamEncoder bodies;
    private readonly ReservedBlob<GuidHandle> moduleId;
    private readonly Dictionary<string, AssemblyReferenceHandle> assemblies = new(StringComparer.Ordinal);
    private readonly Dictionary<(string Assembly, string Type), TypeReferenceHandle> types = [];

    public CilImage(AssemblyName coreAssembly)
    {
        bodies = new(il);
        moduleId = metadata.ReserveGuid();
        moduleId.CreateWriter().WriteBytes(0, moduleId.Content.Length);
        metadata.AddModule(0, metadata.GetOrAddString("module.dll"), moduleId.Handle, default, default);
        metadata.AddAssembly(metadata.GetOrAddString("module"), new Version(0, 0, 0, 0),
            default, default, 0, AssemblyHashAlgorithm.None);

        var objectType = AddType(coreAssembly, "System.Object");
        var firstField = MetadataTokens.FieldDefinitionHandle(1);
        var firstMethod = MetadataTokens.MethodDefinitionHandle(1);
        metadata.AddTypeDefinition(TypeAttributes.NotPublic, default, metadata.GetOrAddString("<Module>"),
            default, firstField, firstMethod);
        metadata.AddTypeDefinition(TypeAttributes.Public | TypeAttributes.Abstract | TypeAttributes.Sealed,
            metadata.GetOrAddString(AirFormat.ExportNamespace), metadata.GetOrAddString(AirFormat.ExportType),
            objectType, firstField, firstMethod);
    }

    public void AddMethod(Signature signature, InstructionEncoder instructions, int maxStack)
    {
        int bodyOffset = bodies.AddMethodBody(instructions, maxStack,
            attributes: MethodBodyAttributes.None);
        metadata.AddMethodDefinition(MethodAttributes.Public | MethodAttributes.Static | MethodAttributes.HideBySig,
            MethodImplAttributes.IL | MethodImplAttributes.Managed,
            metadata.GetOrAddString(signature.Name), EncodeSignature(signature.Returns, signature.Parameters.Select(p => p.Type).ToArray()),
            bodyOffset, MetadataTokens.ParameterHandle(1));
    }

    public MemberReferenceHandle AddExternalMethod(ExternalMethod approved, MethodInfo target)
    {
        var declaringType = target.DeclaringType ?? throw new InvalidOperationException("Missing external type.");
        var assembly = declaringType.Assembly.GetName();
        if (assembly.Name != approved.Assembly || declaringType.FullName != approved.Type ||
            target.Name != approved.Member || !target.IsPublic || !target.IsStatic || target.IsGenericMethod ||
            target.ReturnType.FullName != ClrName(approved.Returns) ||
            !target.GetParameters().Select(parameter => parameter.ParameterType.FullName)
                .SequenceEqual(approved.Parameters.Select(ClrName)))
            throw new InvalidOperationException("Resolved metadata does not match the approved external method.");
        return metadata.AddMemberReference(AddType(assembly, approved.Type),
            metadata.GetOrAddString(approved.Member), EncodeSignature(approved.Returns, approved.Parameters));
    }

    public void Write(string path)
    {
        var image = new BlobBuilder();
        var header = new PEHeaderBuilder(imageCharacteristics: Characteristics.ExecutableImage | Characteristics.Dll);
        var pe = new ManagedPEBuilder(header, new MetadataRootBuilder(metadata), il,
            strongNameSignatureSize: 0, deterministicIdProvider: ContentId);
        var id = pe.Serialize(image);
        // The reserved GUID is still zero when the image is hashed. Complete it before writing any file.
        moduleId.CreateWriter().WriteGuid(id.Guid);
        using var stream = File.Create(path);
        image.WriteContentTo(stream);
    }

    private TypeReferenceHandle AddType(AssemblyName assembly, string fullName)
    {
        string name = assembly.Name ?? throw new InvalidOperationException("Missing assembly name.");
        string identity = assembly.FullName;
        var key = (identity, fullName);
        if (types.TryGetValue(key, out var type))
            return type;
        if (!assemblies.TryGetValue(identity, out var reference))
        {
            reference = metadata.AddAssemblyReference(metadata.GetOrAddString(name), assembly.Version!,
                string.IsNullOrEmpty(assembly.CultureName) ? default : metadata.GetOrAddString(assembly.CultureName),
                metadata.GetOrAddBlob(assembly.GetPublicKeyToken() ?? []), 0, default);
            assemblies.Add(identity, reference);
        }

        int separator = fullName.LastIndexOf('.');
        type = metadata.AddTypeReference(reference, metadata.GetOrAddString(fullName[..separator]),
            metadata.GetOrAddString(fullName[(separator + 1)..]));
        types.Add(key, type);
        return type;
    }

    private BlobHandle EncodeSignature(AirType returns, IReadOnlyList<AirType> parameters)
    {
        var blob = new BlobBuilder();
        new BlobEncoder(blob).MethodSignature().Parameters(parameters.Count, result => EncodeType(result.Type(), returns), args =>
        {
            foreach (var parameter in parameters)
                EncodeType(args.AddParameter().Type(), parameter);
        });
        return metadata.GetOrAddBlob(blob);
    }

    private static void EncodeType(SignatureTypeEncoder encoder, AirType type)
    {
        if (type == AirType.I32)
            encoder.Int32();
        else
            encoder.Boolean();
    }

    private static string ClrName(AirType type) => type == AirType.I32 ? "System.Int32" : "System.Boolean";

    private static BlobContentId ContentId(IEnumerable<Blob> blobs)
    {
        using var hash = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        foreach (var blob in blobs)
            hash.AppendData(blob.GetBytes().AsSpan());
        return BlobContentId.FromHash(hash.GetHashAndReset());
    }
}
