using System.Collections.Immutable;
using System.Reflection;
using System.Reflection.Metadata;
using System.Reflection.Metadata.Ecma335;

namespace AIRSharp;

public static class CilBackend
{
    public static void Emit(ApprovedModule approved, string assemblyPath,
        Func<ExternalMethod, MethodInfo>? resolveExternal = null, Assembly? targetCoreAssembly = null)
    {
        var module = approved.Validated;
        var image = new CilImage((targetCoreAssembly ?? typeof(object).Assembly).GetName());
        var methods = module.Module.Functions.Select((function, index) =>
            (function.Signature.Id, Handle: MetadataTokens.MethodDefinitionHandle(index + 1)))
            .ToDictionary(method => method.Id, method => method.Handle, StringComparer.Ordinal);
        var external = new Dictionary<(string, string), MemberReferenceHandle>();

        MemberReferenceHandle Resolve(ExternalCall call)
        {
            var key = (call.Reference, call.Api);
            if (!external.TryGetValue(key, out var reference))
            {
                var method = module.ExternalMethods[key];
                var target = resolveExternal?.Invoke(method)
                    ?? throw new InvalidOperationException("Missing external metadata resolver.");
                reference = image.AddExternalMethod(method, target);
                external.Add(key, reference);
            }
            return reference;
        }

        foreach (var function in CanonicalLowering.Lower(approved))
        {
            var emitter = new Emitter(function.Signature, methods, Resolve);
            int maxStack = emitter.Emit(function.Body);
            emitter.Instructions.OpCode(ILOpCode.Ret);
            image.AddMethod(function.Signature, emitter.Instructions, maxStack);
        }

        image.Write(assemblyPath);
    }

    private sealed class Emitter(Signature signature, Dictionary<string, MethodDefinitionHandle> methods,
        Func<ExternalCall, MemberReferenceHandle> resolveExternal)
    {
        private readonly Dictionary<string, int> parameters = signature.Parameters.Select((parameter, index) =>
            (parameter.Id, index)).ToDictionary(parameter => parameter.Id, parameter => parameter.index, StringComparer.Ordinal);

        public InstructionEncoder Instructions { get; } = new(new BlobBuilder(), new ControlFlowBuilder());

        // Return the peak stack usage above the incoming height. Every expression leaves one value.
        public int Emit(Expression expression)
        {
            switch (expression)
            {
                case Constant constant:
                    int value = constant.Value.Type == AirType.I32 ? constant.Value.Integer : constant.Value.Boolean ? 1 : 0;
                    Instructions.OpCode(ILOpCode.Ldc_i4);
                    Instructions.CodeBuilder.WriteInt32(value);
                    return 1;
                case Argument argument:
                    Instructions.OpCode(ILOpCode.Ldarg);
                    Instructions.CodeBuilder.WriteUInt16((ushort)parameters[argument.ParameterId]);
                    return 1;
                case Binary binary:
                    int peak = EmitPair(binary.Left, binary.Right);
                    EmitBinaryOperator(binary.Operator);
                    return peak;
                case Conditional conditional:
                    return EmitConditional(conditional);
                case Call call:
                    int callPeak = EmitArguments(call.Arguments);
                    Instructions.Call(methods[call.FunctionId]);
                    return callPeak;
                case ExternalCall call:
                    int externalPeak = EmitArguments(call.Arguments);
                    Instructions.Call(resolveExternal(call));
                    return externalPeak;
                default:
                    throw new InvalidOperationException("Unknown AIR expression.");
            }
        }

        private int EmitPair(Expression left, Expression right) => Math.Max(Emit(left), 1 + Emit(right));

        private int EmitArguments(ImmutableArray<Expression> arguments)
        {
            int peak = 1;
            for (int index = 0; index < arguments.Length; index++)
                peak = Math.Max(peak, index + Emit(arguments[index]));
            return peak;
        }

        private int EmitConditional(Conditional conditional)
        {
            var whenTrue = conditional.Then;
            var whenFalse = conditional.Else;
            int peak;
            if (conditional.Condition is Binary { Operator: BinaryOperator.Le } comparison)
            {
                // Only local primitive loads are interchangeable. Compound operands and calls must
                // still evaluate left-to-right even when the conditional tests the complement.
                bool canReverse = comparison.Left is Argument or Constant && comparison.Right is Argument or Constant;
                peak = canReverse ? EmitPair(comparison.Right, comparison.Left) : EmitPair(comparison.Left, comparison.Right);
                Instructions.OpCode(canReverse ? ILOpCode.Clt : ILOpCode.Cgt);
                (whenTrue, whenFalse) = (whenFalse, whenTrue);
            }
            else
            {
                peak = Emit(conditional.Condition);
            }

            var otherwise = Instructions.DefineLabel();
            var end = Instructions.DefineLabel();
            Instructions.Branch(ILOpCode.Brfalse, otherwise);
            peak = Math.Max(peak, Emit(whenTrue));
            Instructions.Branch(ILOpCode.Br, end);
            Instructions.MarkLabel(otherwise);
            peak = Math.Max(peak, Emit(whenFalse));
            Instructions.MarkLabel(end);
            return peak;
        }

        private void EmitBinaryOperator(BinaryOperator operation)
        {
            Instructions.OpCode(operation switch
            {
                BinaryOperator.Add => ILOpCode.Add_ovf,
                BinaryOperator.Sub => ILOpCode.Sub_ovf,
                BinaryOperator.Mul => ILOpCode.Mul_ovf,
                BinaryOperator.Eq => ILOpCode.Ceq,
                BinaryOperator.Lt => ILOpCode.Clt,
                BinaryOperator.Le => ILOpCode.Cgt,
                _ => throw new InvalidOperationException("Unknown AIR operator.")
            });
            if (operation == BinaryOperator.Le)
            {
                Instructions.OpCode(ILOpCode.Ldc_i4_0);
                Instructions.OpCode(ILOpCode.Ceq);
            }
        }
    }
}
