using System.Buffers.Binary;
using System.Collections.Immutable;
using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;
using Xunit;

namespace AIRSharp.Tests;

public sealed class CilReproducibilityTests : IDisposable
{
    private readonly DirectoryInfo workspace = Directory.CreateTempSubdirectory("air-cil-");
    private readonly Toolchain toolchain = new();

    [Fact]
    public void ComplementarySignedLeafConditionsProduceTheSameCompleteImage()
    {
        var signature = new Signature("result", "Result", [new("x", AirType.I32), new("y", AirType.I32)], AirType.I32);
        var less = new AirFunction(signature, false, new Conditional("outer",
            new Binary("lt", BinaryOperator.Lt, new Argument("read_x", "x"), new Argument("read_y", "y")),
            Number("less_value", int.MinValue), Number("else_value", int.MaxValue)));
        var complementary = new AirFunction(signature, false, new Conditional("other",
            new Binary("le", BinaryOperator.Le, new Argument("read_y", "y"), new Argument("read_x", "x")),
            Number("else_value", int.MaxValue), Number("less_value", int.MinValue)));

        string first = Emit("less", less);
        string second = Emit("complementary", complementary);
        Assert.Equal(File.ReadAllBytes(first), File.ReadAllBytes(second));
        Assert.Equal(ImageId(first), ImageId(second));
        Assert.NotEqual(Guid.Empty, ImageId(first).Mvid);
        Assert.Equal((byte)0xFE, Body(first, "Result").Code[8]);
        Assert.Equal((byte)0x04, Body(first, "Result").Code[9]); // Signed clt.
    }

    [Fact]
    public void MethodBodyAndPublicMetadataBothContributeToTheMvid()
    {
        var signature = new Signature("result", "Result", [], AirType.I32);
        var function = new AirFunction(signature, false, Number("value", 10));
        string original = Emit("original", function);
        string changedBody = Emit("changed-body", function with { Body = Number("value", 11) });
        string changedSignature = Emit("changed-export", function with { Signature = signature with { Name = "Changed" } });

        Assert.NotEqual(ImageId(original).Mvid, ImageId(changedBody).Mvid);
        Assert.NotEqual(ImageId(original).Mvid, ImageId(changedSignature).Mvid);
        Assert.Equal(Body(original, "Result").Code, Body(changedSignature, "Changed").Code);
    }

    [Fact]
    public void CompoundOperandsRetainCallOrderAndBranchesRemainSeparate()
    {
        var left = new AirFunction(new("left", "Left", [], AirType.I32), true,
            new Binary("overflow", BinaryOperator.Add, Number("max", int.MaxValue), Number("one", 1)));
        var right = new AirFunction(new("right", "Right", [], AirType.I32), false, Number("min", int.MinValue));
        var compare = new AirFunction(new("result", "Result", [], AirType.I32), true, new Conditional("select",
            new Binary("le", BinaryOperator.Le, new Call("call_left", "left", []), new Call("call_right", "right", [])),
            Number("then", 1), Number("else", 2)));

        string path = Emit("compound", compare, left, right);
        var code = Body(path, "Result").Code;
        Assert.Equal((byte)0x28, code[0]);
        Assert.Equal(0x06000002, BinaryPrimitives.ReadInt32LittleEndian(code.AsSpan(1)));
        Assert.Equal((byte)0x28, code[5]);
        Assert.Equal(0x06000003, BinaryPrimitives.ReadInt32LittleEndian(code.AsSpan(6)));
        Assert.Equal(new byte[] { 0xFE, 0x02, 0x39 }, code[10..13]); // Signed cgt, then brfalse.
    }

    [Fact]
    public void AForwardCallWithSixteenOperandsReceivesAStackHeaderLargeEnoughForIlVerify()
    {
        var parameters = Enumerable.Range(0, 16).Select(i => new Parameter($"a{i}", AirType.I32)).ToImmutableArray();
        var arguments = Enumerable.Range(0, 16).Select(i => (Expression)Number($"c{i}", i)).ToImmutableArray();
        var caller = new AirFunction(new("result", "Result", [], AirType.I32), false, new Call("wide", "callee", arguments));
        var callee = new AirFunction(new("callee", "Callee", parameters, AirType.I32), false, new Argument("last", "a15"));
        string path = Emit("wide-stack", caller, callee);
        Assert.Equal(16, Body(path, "Result").MaxStack);
    }

    private string Emit(string name, params AirFunction[] functions)
    {
        var module = new AirModule("compiler_probe", [.. functions]);
        var contract = new ApprovedContract(module.Id, functions.Select(f => new ApprovedFunction(f.Signature, f.DeclaresOverflow))
            .ToImmutableArray());
        var approved = Validator.Approve(Validator.Validate(module), contract);
        string path = Path.Combine(workspace.FullName, name + ".dll");
        CilBackend.Emit(approved, path);
        AssemblyVerifier.Verify(approved, path, toolchain.FrameworkAssembly("cil"));
        toolchain.VerifyIl(path, "cil");
        return path;
    }

    private static Constant Number(string id, int value) => new(id, AirValue.From(value));

    private static (Guid Mvid, int Timestamp) ImageId(string path)
    {
        using var pe = new PEReader(File.OpenRead(path));
        var reader = pe.GetMetadataReader();
        return (reader.GetGuid(reader.GetModuleDefinition().Mvid), pe.PEHeaders.CoffHeader.TimeDateStamp);
    }

    private static (byte[] Code, int MaxStack) Body(string path, string name)
    {
        using var pe = new PEReader(File.OpenRead(path));
        var reader = pe.GetMetadataReader();
        var method = reader.MethodDefinitions.Select(reader.GetMethodDefinition)
            .Single(m => reader.GetString(m.Name) == name);
        var body = pe.GetMethodBody(method.RelativeVirtualAddress);
        return (body.GetILBytes()!, body.MaxStack);
    }

    public void Dispose() => workspace.Delete(recursive: true);
}
