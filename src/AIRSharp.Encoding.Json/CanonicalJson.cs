using System.Text.Json;

namespace AIRSharp;

public static class CanonicalJson
{
    public static byte[] Module(AirModule module) => Encode(writer =>
    {
        writer.WriteStartObject();
        writer.WriteStartArray("functions");
        foreach (var function in module.Functions)
        {
            writer.WriteStartObject();
            writer.WritePropertyName("body");
            WriteExpression(writer, function.Body);
            WriteEmptyEffects(writer);
            WriteFailures(writer, "failures", function.DeclaresOverflow);
            WriteSignature(writer, function.Signature);
            writer.WriteEndObject();
        }
        writer.WriteEndArray();
        writer.WriteString("moduleId", module.Id);
        if (!module.References.IsEmpty)
        {
            writer.WriteStartArray("references");
            foreach (var reference in module.References.Order(StringComparer.Ordinal))
                writer.WriteStringValue(reference);
            writer.WriteEndArray();
        }
        writer.WriteString("schemaVersion", module.References.IsEmpty ? AirFormat.Version : "0.2");
        writer.WriteEndObject();
    });

    public static byte[] Contract(ApprovedContract contract) => Encode(writer =>
    {
        writer.WriteStartObject();
        writer.WriteStartArray("functions");
        foreach (var function in contract.Functions)
        {
            writer.WriteStartObject();
            WriteFailures(writer, "allowedFailures", function.AllowsOverflow);
            WriteEmptyEffects(writer);
            WriteSignature(writer, function.Signature);
            writer.WriteEndObject();
        }
        writer.WriteEndArray();
        writer.WriteString("moduleId", contract.ModuleId);
        writer.WriteString("schemaVersion", AirFormat.Version);
        writer.WriteEndObject();
    });

    public static string BodyHash(Expression expression) =>
        AirFormat.Hash(Encode(writer => WriteExpression(writer, expression)));

    private static byte[] Encode(Action<Utf8JsonWriter> write)
    {
        using var buffer = new MemoryStream();
        using (var writer = new Utf8JsonWriter(buffer))
            write(writer);
        return buffer.ToArray();
    }

    private static void WriteSignature(Utf8JsonWriter writer, Signature signature)
    {
        writer.WriteString("id", signature.Id);
        writer.WriteString("name", signature.Name);
        writer.WriteStartArray("parameters");
        foreach (var parameter in signature.Parameters)
        {
            writer.WriteStartObject();
            writer.WriteString("id", parameter.Id);
            writer.WriteString("type", TypeName(parameter.Type));
            writer.WriteEndObject();
        }
        writer.WriteEndArray();
        writer.WriteString("returns", TypeName(signature.Returns));
    }

    private static void WriteEmptyEffects(Utf8JsonWriter writer)
    {
        writer.WriteStartArray("effects");
        writer.WriteEndArray();
    }

    private static void WriteFailures(Utf8JsonWriter writer, string key, bool overflow)
    {
        writer.WriteStartArray(key);
        if (overflow)
            writer.WriteStringValue("overflow");
        writer.WriteEndArray();
    }

    private static void WriteExpression(Utf8JsonWriter writer, Expression expression)
    {
        writer.WriteStartObject();
        switch (expression)
        {
            case ExternalCall external:
                writer.WriteString("api", external.Api);
                writer.WriteStartArray("args");
                foreach (var operand in external.Arguments)
                    WriteExpression(writer, operand);
                writer.WriteEndArray();
                writer.WriteString("id", external.Id);
                writer.WriteString("op", "call_external");
                writer.WriteString("reference", external.Reference);
                break;
            case Constant constant:
                writer.WriteString("id", constant.Id);
                writer.WriteString("op", "const");
                writer.WriteString("type", TypeName(constant.Value.Type));
                writer.WritePropertyName("value");
                if (constant.Value.Type == AirType.Bool)
                    writer.WriteBooleanValue(constant.Value.Boolean);
                else
                    writer.WriteNumberValue(constant.Value.Integer);
                break;
            case Argument argument:
                writer.WriteString("id", argument.Id);
                writer.WriteString("op", "arg");
                writer.WriteString("parameter", argument.ParameterId);
                break;
            case Binary binary:
                writer.WriteString("id", binary.Id);
                writer.WritePropertyName("left");
                WriteExpression(writer, binary.Left);
                writer.WriteString("op", binary.Operator.ToString().ToLowerInvariant());
                writer.WritePropertyName("right");
                WriteExpression(writer, binary.Right);
                break;
            case Conditional conditional:
                writer.WritePropertyName("condition");
                WriteExpression(writer, conditional.Condition);
                writer.WritePropertyName("else");
                WriteExpression(writer, conditional.Else);
                writer.WriteString("id", conditional.Id);
                writer.WriteString("op", "if");
                writer.WritePropertyName("then");
                WriteExpression(writer, conditional.Then);
                break;
            case Call call:
                writer.WriteStartArray("args");
                foreach (var argument in call.Arguments)
                    WriteExpression(writer, argument);
                writer.WriteEndArray();
                writer.WriteString("function", call.FunctionId);
                writer.WriteString("id", call.Id);
                writer.WriteString("op", "call");
                break;
            default:
                throw new InvalidOperationException("Unknown AIR expression.");
        }
        writer.WriteEndObject();
    }

    private static string TypeName(AirType type) => type == AirType.I32 ? "i32" : "bool";
}
