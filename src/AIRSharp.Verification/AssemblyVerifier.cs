using System.Reflection;
using System.Reflection.Emit;
using System.Reflection.Metadata;
using System.Reflection.Metadata.Ecma335;
using System.Reflection.PortableExecutable;

namespace AIRSharp;

public static class AssemblyVerifier
{
    private static readonly OpCode[] Instructions =
    [
        OpCodes.Nop, OpCodes.Ret, OpCodes.Pop, OpCodes.Dup,
        OpCodes.Ldarg, OpCodes.Ldarg_S, OpCodes.Ldarg_0, OpCodes.Ldarg_1, OpCodes.Ldarg_2, OpCodes.Ldarg_3,
        OpCodes.Ldc_I4, OpCodes.Ldc_I4_S, OpCodes.Ldc_I4_M1, OpCodes.Ldc_I4_0, OpCodes.Ldc_I4_1,
        OpCodes.Ldc_I4_2, OpCodes.Ldc_I4_3, OpCodes.Ldc_I4_4, OpCodes.Ldc_I4_5, OpCodes.Ldc_I4_6,
        OpCodes.Ldc_I4_7, OpCodes.Ldc_I4_8,
        OpCodes.Ldloc, OpCodes.Ldloc_S, OpCodes.Ldloc_0, OpCodes.Ldloc_1, OpCodes.Ldloc_2, OpCodes.Ldloc_3,
        OpCodes.Stloc, OpCodes.Stloc_S, OpCodes.Stloc_0, OpCodes.Stloc_1, OpCodes.Stloc_2, OpCodes.Stloc_3,
        OpCodes.Add_Ovf, OpCodes.Sub_Ovf, OpCodes.Mul_Ovf, OpCodes.Ceq, OpCodes.Clt, OpCodes.Cgt,
        OpCodes.Br, OpCodes.Br_S, OpCodes.Brtrue, OpCodes.Brtrue_S, OpCodes.Brfalse, OpCodes.Brfalse_S,
        OpCodes.Beq, OpCodes.Beq_S, OpCodes.Bne_Un, OpCodes.Bne_Un_S, OpCodes.Bgt, OpCodes.Bgt_S,
        OpCodes.Bge, OpCodes.Bge_S, OpCodes.Blt, OpCodes.Blt_S, OpCodes.Ble, OpCodes.Ble_S, OpCodes.Call
    ];

    private static readonly Dictionary<ushort, OpCode> AllowedInstructions =
        Instructions.ToDictionary(code => unchecked((ushort)code.Value));

    private static readonly HashSet<(string Namespace, string Name)> FrameworkTypes =
    [
        ("System", "Object"),
        ("System.Runtime.CompilerServices", "CompilationRelaxationsAttribute"),
        ("System.Runtime.CompilerServices", "RuntimeCompatibilityAttribute"),
        ("System.Runtime.CompilerServices", "RefSafetyRulesAttribute"),
        ("System.Diagnostics", "DebuggableAttribute"),
        ("", "DebuggingModes")
    ];

    public static void Verify(ApprovedModule approved, string assemblyPath, string frameworkAssemblyPath) =>
        Verify(approved.Contract, assemblyPath, frameworkAssemblyPath);

    public static void Verify(ApprovedContract contract, string assemblyPath, string frameworkAssemblyPath)
    {
        try
        {
            using var stream = File.OpenRead(assemblyPath);
            using var pe = new PEReader(stream);
            var header = pe.PEHeaders.CorHeader;
            Require(pe.HasMetadata && header is not null && header.Flags.HasFlag(CorFlags.ILOnly) &&
                    (header.Flags & CorFlags.NativeEntryPoint) == 0 && header.EntryPointTokenOrRelativeVirtualAddress == 0,
                "The output is not a managed library.");

            var reader = pe.GetMetadataReader();
            Require(reader.IsAssembly && reader.TypeDefinitions.Count == 2 && reader.FieldDefinitions.Count == 0 &&
                    reader.GetTableRowCount(TableIndex.ModuleRef) == 0 &&
                    reader.AssemblyFiles.Count == 0 &&
                    reader.GetTableRowCount(TableIndex.ExportedType) == 0 &&
                    reader.GetTableRowCount(TableIndex.ManifestResource) == 0,
                "Unexpected type, native reference, file, or resource metadata.");
            VerifyReferences(reader, frameworkAssemblyPath);

            var module = reader.GetTypeDefinition(reader.TypeDefinitions.First());
            var exports = reader.GetTypeDefinition(reader.TypeDefinitions.Last());
            Require(reader.GetString(module.Name) == "<Module>" && module.GetMethods().Count == 0,
                "Module initializer or unexpected module definition.");
            const TypeAttributes exportedClass = TypeAttributes.Public | TypeAttributes.Abstract | TypeAttributes.Sealed;
            Require(reader.GetString(exports.Namespace) == AirFormat.ExportNamespace &&
                    reader.GetString(exports.Name) == AirFormat.ExportType &&
                    (exports.Attributes & (TypeAttributes.VisibilityMask | TypeAttributes.Abstract | TypeAttributes.Sealed)) == exportedClass &&
                    exports.BaseType.Kind == HandleKind.TypeReference &&
                    TypeName(reader, (TypeReferenceHandle)exports.BaseType) == ("System", "Object") &&
                    exports.GetInterfaceImplementations().Count == 0 &&
                    exports.GetProperties().Count == 0 && exports.GetEvents().Count == 0 &&
                    exports.GetGenericParameters().Count == 0,
                "Unexpected exported type.");

            var signatures = contract.Functions.ToDictionary(f => f.Signature.Name, f => f.Signature, StringComparer.Ordinal);
            var handles = exports.GetMethods().ToHashSet();
            Require(handles.Count == signatures.Count && reader.MethodDefinitions.Count == signatures.Count,
                "Unexpected number of methods.");

            foreach (var handle in handles)
            {
                var method = reader.GetMethodDefinition(handle);
                string name = reader.GetString(method.Name);
                if (!signatures.Remove(name, out var expected))
                    throw Fault("Unexpected or duplicate method name.");
                VerifySignature(reader, method, expected);
                VerifyBody(pe.GetMethodBody(method.RelativeVirtualAddress), handles);
            }
        }
        catch (BadImageFormatException)
        {
            throw Fault("Malformed .NET image.");
        }
    }

    private static void VerifyReferences(MetadataReader reader, string frameworkAssemblyPath)
    {
        Require(reader.AssemblyReferences.Count == 1, "Expected exactly one CLR/BCL assembly reference.");
        var referenceHandle = reader.AssemblyReferences.First();
        var reference = reader.GetAssemblyReference(referenceHandle);
        var expected = AssemblyName.GetAssemblyName(frameworkAssemblyPath);
        var expectedKey = reference.Flags.HasFlag(AssemblyFlags.PublicKey)
            ? expected.GetPublicKey()
            : expected.GetPublicKeyToken();
        Require(reader.GetString(reference.Name) == expected.Name && reference.Version == expected.Version &&
                reader.GetString(reference.Culture) == (expected.CultureName ?? "") &&
                (reference.Flags & ~AssemblyFlags.PublicKey) == 0 &&
                expectedKey is { Length: > 0 } && reader.GetBlobBytes(reference.PublicKeyOrToken).SequenceEqual(expectedKey),
            "Assembly reference differs from the pinned framework assembly.");

        foreach (var handle in reader.TypeReferences)
        {
            var type = reader.GetTypeReference(handle);
            var name = TypeName(reader, handle);
            Require(FrameworkTypes.Contains(name), "Unexpected external type reference.");
            if (name == ("", "DebuggingModes"))
                Require(type.ResolutionScope.Kind == HandleKind.TypeReference &&
                        TypeName(reader, (TypeReferenceHandle)type.ResolutionScope) == ("System.Diagnostics", "DebuggableAttribute"),
                    "Unexpected nested framework type.");
            else
                Require(type.ResolutionScope.Equals((EntityHandle)referenceHandle), "External type resolves outside the framework.");
        }

        foreach (var handle in reader.MemberReferences)
        {
            var member = reader.GetMemberReference(handle);
            Require(member.Parent.Kind == HandleKind.TypeReference && reader.GetString(member.Name) == ".ctor" &&
                    TypeName(reader, (TypeReferenceHandle)member.Parent).Name is
                        "CompilationRelaxationsAttribute" or "RuntimeCompatibilityAttribute" or
                        "RefSafetyRulesAttribute" or "DebuggableAttribute",
                "External member reference is not a compiler metadata attribute.");
        }
    }

    private static (string Namespace, string Name) TypeName(MetadataReader reader, TypeReferenceHandle handle)
    {
        var type = reader.GetTypeReference(handle);
        return (reader.GetString(type.Namespace), reader.GetString(type.Name));
    }

    private static void VerifySignature(MetadataReader reader, MethodDefinition method, Signature expected)
    {
        const MethodAttributes allowed = MethodAttributes.Public | MethodAttributes.Static | MethodAttributes.HideBySig;
        Require((method.Attributes & ~allowed) == 0 &&
                (method.Attributes & (MethodAttributes.MemberAccessMask | MethodAttributes.Static)) ==
                    (MethodAttributes.Public | MethodAttributes.Static) &&
                method.ImplAttributes == (MethodImplAttributes.IL | MethodImplAttributes.Managed) &&
                method.RelativeVirtualAddress != 0 && method.GetGenericParameters().Count == 0,
            "Method is outside the permitted public static IL surface.");

        var blob = reader.GetBlobReader(method.Signature);
        var header = blob.ReadSignatureHeader();
        Require(header.RawValue == 0 && blob.ReadCompressedInteger() == expected.Parameters.Length &&
                blob.ReadSignatureTypeCode() == ClrType(expected.Returns),
            "Method header or return type differs from the contract.");
        foreach (var parameter in expected.Parameters)
            Require(blob.ReadSignatureTypeCode() == ClrType(parameter.Type), "Method parameter type differs from the contract.");
        Require(blob.RemainingBytes == 0, "Unexpected method signature metadata.");
    }

    private static SignatureTypeCode ClrType(AirType type) =>
        type == AirType.I32 ? SignatureTypeCode.Int32 : SignatureTypeCode.Boolean;

    private static void VerifyBody(MethodBodyBlock body, HashSet<MethodDefinitionHandle> methodHandles)
    {
        Require(body.ExceptionRegions.Length == 0, "Exception regions are not part of AIR.");
        var il = body.GetILReader();
        while (il.RemainingBytes > 0)
        {
            ushort value = il.ReadByte();
            if (value == 0xFE)
                value = (ushort)(0xFE00 | il.ReadByte());
            if (!AllowedInstructions.TryGetValue(value, out var opcode))
                throw Fault($"IL opcode 0x{value:x4} is not allowed.");

            switch (opcode.OperandType)
            {
                case OperandType.InlineNone:
                    break;
                case OperandType.ShortInlineI:
                case OperandType.ShortInlineVar:
                    il.ReadByte();
                    break;
                case OperandType.InlineVar:
                    il.ReadUInt16();
                    break;
                case OperandType.InlineI:
                    il.ReadInt32();
                    break;
                case OperandType.ShortInlineBrTarget:
                    Require(il.ReadSByte() >= 0, "Backward IL branches are forbidden.");
                    break;
                case OperandType.InlineBrTarget:
                    Require(il.ReadInt32() >= 0, "Backward IL branches are forbidden.");
                    break;
                case OperandType.InlineMethod:
                    var handle = MetadataTokens.EntityHandle(il.ReadInt32());
                    Require(handle.Kind == HandleKind.MethodDefinition && methodHandles.Contains((MethodDefinitionHandle)handle),
                        "IL calls may target only internal exported methods.");
                    break;
                default:
                    throw Fault("Unexpected IL operand.");
            }
        }
    }

    private static void Require(bool condition, string message)
    {
        if (!condition)
            throw Fault(message);
    }

    private static AirException Fault(string message) => new("AIR4002", message);
}
