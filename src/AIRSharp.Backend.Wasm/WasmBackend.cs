using System.Text;

namespace AIRSharp;

public static class WasmBackend
{
    private const byte I32 = 0x7f;
    private const byte I64 = 0x7e;
    private const byte EmptyBlock = 0x40;

    public static byte[] Generate(ApprovedModule approved)
    {
        var module = approved.Validated.Module;
        if (!module.References.IsEmpty)
            throw new AirException("AIR3006", "The WebAssembly backend supports AIR 0.1 without external references.");

        using var image = new MemoryStream();
        image.Write([0x00, 0x61, 0x73, 0x6d, 0x01, 0x00, 0x00, 0x00]);
        var functions = module.Functions.Select((function, index) => (function.Signature.Id, index))
            .ToDictionary(field => field.Id, field => field.index, StringComparer.Ordinal);
        int count = module.Functions.Length;

        Section(image, 1, types =>
        {
            types.Unsigned(count);
            foreach (var function in module.Functions)
            {
                types.Op(0x60);
                types.Unsigned(function.Signature.Parameters.Length);
                foreach (var parameter in function.Signature.Parameters)
                    types.Op(I32);
                types.Unsigned(1);
                types.Op(I32);
            }
        });
        Section(image, 3, declarations =>
        {
            declarations.Unsigned(count);
            for (int index = 0; index < count; index++)
                declarations.Unsigned(index);
        });
        Section(image, 7, exports =>
        {
            exports.Unsigned(count);
            for (int index = 0; index < count; index++)
            {
                byte[] name = Encoding.UTF8.GetBytes(module.Functions[index].Signature.Name);
                exports.Unsigned(name.Length);
                exports.Write(name);
                exports.Op(0);
                exports.Unsigned(index);
            }
        });
        Section(image, 10, code =>
        {
            code.Unsigned(count);
            foreach (var function in CanonicalLowering.Lower(approved))
            {
                using var body = new Encoder();
                body.Unsigned(1); // One local group with the i64 temporary for checked arithmetic.
                body.Unsigned(1);
                body.Op(I64);
                new Emitter(function.Signature, functions, body).Emit(function.Body);
                body.Op(0x0b);
                code.Block(body);
            }
        });
        return image.ToArray();
    }

    private sealed class Emitter(Signature signature, Dictionary<string, int> functions, Encoder code)
    {
        private readonly Dictionary<string, int> parameters = signature.Parameters
            .Select((parameter, index) => (parameter.Id, index))
            .ToDictionary(field => field.Id, field => field.index, StringComparer.Ordinal);
        private readonly int wideLocal = signature.Parameters.Length;

        public void Emit(Expression expression)
        {
            switch (expression)
            {
                case Argument argument:
                    Local(0x20, parameters[argument.ParameterId]);
                    break;
                case Constant constant:
                    code.Op(0x41);
                    code.Signed(constant.Value.Type == AirType.I32 ? constant.Value.Integer : constant.Value.Boolean ? 1 : 0);
                    break;
                case Binary binary:
                    EmitBinary(binary);
                    break;
                case Conditional conditional:
                    EmitConditional(conditional);
                    break;
                case Call call:
                    foreach (var argument in call.Arguments)
                        Emit(argument);
                    code.Op(0x10);
                    code.Unsigned(functions[call.FunctionId]);
                    break;
                default:
                    throw new AirException("AIR3006", "This expression is unsupported by the WebAssembly backend.");
            }
        }

        private void EmitBinary(Binary binary)
        {
            bool wide = binary.Operator is BinaryOperator.Add or BinaryOperator.Sub or BinaryOperator.Mul;
            Emit(binary.Left);
            if (wide)
                code.Op(0xac); // i64.extend_i32_s
            Emit(binary.Right);
            if (wide)
                code.Op(0xac);
            code.Op(binary.Operator switch
            {
                BinaryOperator.Add => 0x7c, // i64.add
                BinaryOperator.Sub => 0x7d,
                BinaryOperator.Mul => 0x7e,
                BinaryOperator.Eq => 0x46,
                BinaryOperator.Lt => 0x48,
                BinaryOperator.Le => 0x4c,
                _ => throw new AirException("AIR3006", "Unknown WebAssembly binary operation.")
            });
            if (wide)
                CheckRange();
        }

        private void CheckRange()
        {
            Local(0x21, wideLocal);
            Local(0x20, wideLocal);
            code.Op(0x42);
            code.Signed(int.MinValue);
            code.Op(0x53); // i64.lt_s
            Local(0x20, wideLocal);
            code.Op(0x42);
            code.Signed(int.MaxValue);
            code.Op(0x55); // i64.gt_s
            code.Op(0x72); // i32.or
            code.Op(0x04);
            code.Op(EmptyBlock);
            code.Op(0x00); // The only generated unreachable instruction represents overflow.
            code.Op(0x0b);
            Local(0x20, wideLocal);
            code.Op(0xa7); // i32.wrap_i64
        }

        private void EmitConditional(Conditional conditional)
        {
            var yes = conditional.Then;
            var no = conditional.Else;
            if (conditional.Condition is Binary { Operator: BinaryOperator.Le } comparison)
            {
                bool reversible = comparison.Left is Argument or Constant && comparison.Right is Argument or Constant;
                Emit(reversible ? comparison.Right : comparison.Left);
                Emit(reversible ? comparison.Left : comparison.Right);
                code.Op(reversible ? (byte)0x48 : (byte)0x4a); // Signed lt or gt.
                (yes, no) = (no, yes);
            }
            else
            {
                Emit(conditional.Condition);
            }
            code.Op(0x04);
            code.Op(I32);
            Emit(yes);
            code.Op(0x05);
            Emit(no);
            code.Op(0x0b);
        }

        private void Local(byte instruction, int index)
        {
            code.Op(instruction);
            code.Unsigned(index);
        }
    }

    private static void Section(Stream image, byte id, Action<Encoder> emit)
    {
        using var section = new Encoder();
        emit(section);
        using var prefix = new Encoder();
        prefix.Op(id);
        prefix.Unsigned((int)section.Length);
        prefix.CopyTo(image);
        section.CopyTo(image);
    }

    private sealed class Encoder : IDisposable
    {
        private readonly MemoryStream bytes = new();
        public long Length => bytes.Length;
        public void Op(byte value) => bytes.WriteByte(value);
        public void Write(ReadOnlySpan<byte> value) => bytes.Write(value);

        public void Block(Encoder other)
        {
            Unsigned((int)other.Length);
            other.CopyTo(bytes);
        }

        public void CopyTo(Stream destination) => bytes.WriteTo(destination);

        public void Unsigned(int value)
        {
            uint remaining = (uint)value;
            do
            {
                byte item = (byte)(remaining & 0x7f);
                remaining >>= 7;
                Op(remaining == 0 ? item : (byte)(item | 0x80));
            } while (remaining != 0);
        }

        public void Signed(long value)
        {
            while (true)
            {
                byte item = (byte)(value & 0x7f);
                value >>= 7;
                bool negative = (item & 0x40) != 0;
                if ((value == 0 && !negative) || (value == -1 && negative))
                {
                    Op(item);
                    return;
                }
                Op((byte)(item | 0x80));
            }
        }

        public void Dispose() => bytes.Dispose();
    }
}
