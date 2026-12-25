using System.Text;

namespace AIRSharp;

public static class CSharpBackend
{
    public static string Generate(ApprovedModule approved)
    {
        var module = approved.Validated;
        var source = new StringBuilder();
        source.Append("namespace AIRSharp.Generated;\n\npublic static class AirExports\n{\n");

        foreach (var function in module.Module.Functions)
        {
            var signature = function.Signature;
            var parameters = signature.Parameters.Select((p, index) => $"{TypeName(p.Type)} arg{index}");
            source.Append($"    public static {TypeName(signature.Returns)} {signature.Name}({string.Join(", ", parameters)})\n");
            source.Append("    {\n");
            var emitter = new Emitter(module, signature, source);
            string result = emitter.Emit(function.Body);
            source.Append($"        return {result};\n    }}\n\n");
        }
        source.Append("}\n");
        return source.ToString();
    }

    private static string TypeName(AirType type) => type == AirType.Bool ? "bool" : "int";

    private sealed class Emitter(ValidatedModule module, Signature signature, StringBuilder source)
    {
        private readonly Dictionary<string, int> argumentIndexes = signature.Parameters
            .Select((parameter, index) => (parameter.Id, index))
            .ToDictionary(parameter => parameter.Id, parameter => parameter.index, StringComparer.Ordinal);
        private int indentation = 8;
        private int nextLocal;

        private void Line(string line) => source.Append(' ', indentation).Append(line).Append('\n');

        public string Emit(Expression expression)
        {
            switch (expression)
            {
                case Argument argument:
                    return $"arg{argumentIndexes[argument.ParameterId]}";
                case Constant constant:
                    return Local(expression, constant.Value.ToString());
                case Binary binary:
                    string left = Emit(binary.Left);
                    string right = Emit(binary.Right);
                    string value = binary.Operator switch
                    {
                        BinaryOperator.Add => $"checked({left} + {right})",
                        BinaryOperator.Sub => $"checked({left} - {right})",
                        BinaryOperator.Mul => $"checked({left} * {right})",
                        BinaryOperator.Eq => $"{left} == {right}",
                        BinaryOperator.Lt => $"{left} < {right}",
                        BinaryOperator.Le => $"{left} <= {right}",
                        _ => throw new InvalidOperationException("Unknown AIR operator.")
                    };
                    return Local(expression, value);
                case Call call:
                    var arguments = call.Arguments.Select(Emit).ToArray();
                    string name = module.Functions[call.FunctionId].Signature.Name;
                    return Local(expression, $"{name}({string.Join(", ", arguments)})");
                case ExternalCall call:
                    var target = module.ExternalMethods[(call.Reference, call.Api)];
                    string type = string.Join(".", target.Type.Split('.').Select(part => "@" + part));
                    return Local(expression, $"global::{type}.@{target.Member}({string.Join(", ", call.Arguments.Select(Emit))})");
                case Conditional conditional:
                    string condition = Emit(conditional.Condition);
                    string result = Local(conditional);
                    Line($"if ({condition})");
                    Branch(conditional.Then, result);
                    Line("else");
                    Branch(conditional.Else, result);
                    return result;
                default:
                    throw new InvalidOperationException("Unknown AIR expression.");
            }
        }

        private string Local(Expression expression, string? value = null)
        {
            string name = $"v{nextLocal++}";
            string type = TypeName(module.TypeOf(signature.Id, expression));
            Line(value is null ? $"{type} {name};" : $"{type} {name} = {value};");
            return name;
        }

        private void Branch(Expression expression, string result)
        {
            Line("{");
            indentation += 4;
            string branch = Emit(expression);
            Line($"{result} = {branch};");
            indentation -= 4;
            Line("}");
        }
    }
}
