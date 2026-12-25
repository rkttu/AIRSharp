using System.Reflection;
using System.Reflection.Emit;

namespace AIRSharp;

public static class CilBackend
{
    public static void Emit(ApprovedModule approved, string assemblyPath,
        Func<ExternalMethod, MethodInfo>? resolveExternal = null, Assembly? targetCoreAssembly = null)
    {
        var module = approved.Validated;
        var core = targetCoreAssembly ?? typeof(object).Assembly;
        var assembly = new PersistedAssemblyBuilder(new AssemblyName("module"), core);
        Type ClrType(AirType type) => core.GetType(type == AirType.I32 ? "System.Int32" : "System.Boolean", throwOnError: true)!;
        var exports = assembly.DefineDynamicModule("module.dll").DefineType(
            $"{AirFormat.ExportNamespace}.{AirFormat.ExportType}",
            TypeAttributes.Public | TypeAttributes.Abstract | TypeAttributes.Sealed);

        var methods = new Dictionary<string, MethodBuilder>(StringComparer.Ordinal);
        var external = module.ExternalMethods.ToDictionary(pair => pair.Key, pair =>
            resolveExternal?.Invoke(pair.Value) ?? throw new InvalidOperationException("Missing external metadata resolver."));
        foreach (var function in module.Module.Functions)
        {
            var sig = function.Signature;
            methods[sig.Id] = exports.DefineMethod(sig.Name,
                MethodAttributes.Public | MethodAttributes.Static | MethodAttributes.HideBySig,
                ClrType(sig.Returns), sig.Parameters.Select(p => ClrType(p.Type)).ToArray());
        }

        foreach (var function in module.Module.Functions)
        {
            var parameters = function.Signature.Parameters.Select((parameter, index) => (parameter.Id, index))
                .ToDictionary(parameter => parameter.Id, parameter => parameter.index, StringComparer.Ordinal);
            var il = methods[function.Signature.Id].GetILGenerator();
            EmitExpression(function.Body, il, parameters, methods, external);
            il.Emit(OpCodes.Ret);
        }

        exports.CreateType();
        assembly.Save(assemblyPath);
    }

    private static void EmitExpression(Expression expression, ILGenerator il, Dictionary<string, int> parameters,
        Dictionary<string, MethodBuilder> methods, Dictionary<(string, string), MethodInfo> external)
    {
        switch (expression)
        {
            case Constant constant:
                int value = constant.Value.Type == AirType.I32 ? constant.Value.Integer : constant.Value.Boolean ? 1 : 0;
                il.Emit(OpCodes.Ldc_I4, value);
                break;
            case Argument argument:
                il.Emit(OpCodes.Ldarg, (short)parameters[argument.ParameterId]);
                break;
            case Binary binary:
                EmitExpression(binary.Left, il, parameters, methods, external);
                EmitExpression(binary.Right, il, parameters, methods, external);
                EmitBinaryOperator(binary.Operator, il);
                break;
            case Conditional conditional:
                var otherwise = il.DefineLabel();
                var end = il.DefineLabel();
                EmitExpression(conditional.Condition, il, parameters, methods, external);
                il.Emit(OpCodes.Brfalse, otherwise);
                EmitExpression(conditional.Then, il, parameters, methods, external);
                il.Emit(OpCodes.Br, end);
                il.MarkLabel(otherwise);
                EmitExpression(conditional.Else, il, parameters, methods, external);
                il.MarkLabel(end);
                break;
            case Call call:
                foreach (var argument in call.Arguments)
                    EmitExpression(argument, il, parameters, methods, external);
                il.Emit(OpCodes.Call, methods[call.FunctionId]);
                break;
            case ExternalCall call:
                foreach (var argument in call.Arguments)
                    EmitExpression(argument, il, parameters, methods, external);
                il.Emit(OpCodes.Call, external[(call.Reference, call.Api)]);
                break;
            default:
                throw new InvalidOperationException("Unknown AIR expression.");
        }
    }

    private static void EmitBinaryOperator(BinaryOperator operation, ILGenerator il)
    {
        il.Emit(operation switch
        {
            BinaryOperator.Add => OpCodes.Add_Ovf,
            BinaryOperator.Sub => OpCodes.Sub_Ovf,
            BinaryOperator.Mul => OpCodes.Mul_Ovf,
            BinaryOperator.Eq => OpCodes.Ceq,
            BinaryOperator.Lt => OpCodes.Clt,
            BinaryOperator.Le => OpCodes.Cgt,
            _ => throw new InvalidOperationException("Unknown AIR operator.")
        });
        if (operation == BinaryOperator.Le)
        {
            il.Emit(OpCodes.Ldc_I4_0);
            il.Emit(OpCodes.Ceq);
        }
    }
}
