using System.Collections.Immutable;
using System.Text;
using System.Text.Json;

namespace AIRSharp;

public static class JsonInput
{
    private const int MaxJsonDepth = 128;
    private static readonly UTF8Encoding StrictUtf8 = new(false, true);

    public static byte[] ReadBounded(string path)
    {
        using var stream = File.OpenRead(path);
        var bytes = new byte[AirFormat.DocumentBytes + 1];
        int length = stream.ReadAtLeast(bytes, bytes.Length, false);
        if (length > AirFormat.DocumentBytes)
            throw Limit("", "Input exceeds the 256 KiB limit.");
        return bytes[..length];
    }

    public static JsonDocument ReadDocument(ReadOnlyMemory<byte> bytes)
    {
        if (bytes.Length > AirFormat.DocumentBytes)
            throw Limit("", "Input exceeds the 256 KiB limit.");
        if (bytes.Span.StartsWith(new byte[] { 0xEF, 0xBB, 0xBF }))
            throw Invalid("", "UTF-8 input may not start with a BOM.");
        try
        {
            StrictUtf8.GetCharCount(bytes.Span);
            var reader = new Utf8JsonReader(bytes.Span, new JsonReaderOptions { MaxDepth = MaxJsonDepth + 1 });
            while (reader.Read())
                if (reader.CurrentDepth == MaxJsonDepth &&
                    reader.TokenType is JsonTokenType.StartArray or JsonTokenType.StartObject)
                    throw Limit("", "JSON nesting exceeds the 128-level limit.");

            return JsonDocument.Parse(bytes, new JsonDocumentOptions { MaxDepth = MaxJsonDepth });
        }
        catch (DecoderFallbackException)
        {
            throw Invalid("", "Input is not valid UTF-8.");
        }
        catch (JsonException)
        {
            throw Invalid("", "Malformed JSON.");
        }
    }

    public static AirModule ReadModule(ReadOnlyMemory<byte> bytes, bool external = false)
    {
        using var document = ReadDocument(bytes);
        var root = ReadRoot(document.RootElement, external);
        var references = external
            ? Array(root["references"], "/references", 1, 32)
                .Select(item => Identifier(item.Element, item.Path)).ToImmutableArray()
            : [];
        var functions = ImmutableArray.CreateBuilder<AirFunction>();
        int moduleNodes = 0;
        foreach (var (element, path) in Array(root["functions"], "/functions", 1, AirFormat.MaxFunctions))
        {
            var fields = new Fields(element, path);
            fields.Require("id", "name", "parameters", "returns", "effects", "failures", "body");
            var signature = ReadSignature(fields, path);
            var counts = new NodeCounts();
            var body = ReadExpression(fields["body"], path + "/body", 1, counts, external);
            moduleNodes += counts.Nodes;
            if (moduleNodes > AirFormat.MaxModuleNodes)
                throw Limit(path + "/body", "Module expression node limit exceeded.");
            functions.Add(new(signature, ReadFailures(fields["failures"], path + "/failures"), body));
        }
        return new(Identifier(root["moduleId"], "/moduleId"), functions.ToImmutable()) { References = references };
    }

    public static ApprovedContract ReadContract(ReadOnlyMemory<byte> bytes)
    {
        using var document = ReadDocument(bytes);
        var root = ReadRoot(document.RootElement);
        var functions = ImmutableArray.CreateBuilder<ApprovedFunction>();
        foreach (var (element, path) in Array(root["functions"], "/functions", 1, AirFormat.MaxFunctions))
        {
            var fields = new Fields(element, path);
            fields.Require("id", "name", "parameters", "returns", "effects", "allowedFailures");
            functions.Add(new(ReadSignature(fields, path),
                ReadFailures(fields["allowedFailures"], path + "/allowedFailures")));
        }
        return new(Identifier(root["moduleId"], "/moduleId"), functions.ToImmutable());
    }

    private static Fields ReadRoot(JsonElement element, bool external = false)
    {
        var root = new Fields(element, "");
        root.Require(external ? ["schemaVersion", "moduleId", "functions", "references"] : ["schemaVersion", "moduleId", "functions"]);
        string version = external ? "0.2" : AirFormat.Version;
        if (String(root["schemaVersion"], "/schemaVersion") != version)
            throw Invalid("/schemaVersion", $"This command requires AIR {version}.");
        return root;
    }

    private static Signature ReadSignature(Fields fields, string path)
    {
        var effects = fields["effects"];
        if (effects.ValueKind != JsonValueKind.Array || effects.GetArrayLength() != 0)
            throw new AirException("AIR3002", "External effects are forbidden.", path + "/effects");

        var parameters = ImmutableArray.CreateBuilder<Parameter>();
        foreach (var (element, itemPath) in Array(fields["parameters"], path + "/parameters", 0, AirFormat.MaxParameters))
        {
            var parameter = new Fields(element, itemPath);
            parameter.Require("id", "type");
            parameters.Add(new(Identifier(parameter["id"], itemPath + "/id"),
                ReadType(parameter["type"], itemPath + "/type")));
        }

        return new(Identifier(fields["id"], path + "/id"),
            Identifier(fields["name"], path + "/name", exportName: true),
            parameters.ToImmutable(), ReadType(fields["returns"], path + "/returns"));
    }

    private static Expression ReadExpression(JsonElement element, string path, int depth, NodeCounts counts, bool external)
    {
        if (depth > AirFormat.MaxExpressionDepth || ++counts.Nodes > AirFormat.MaxFunctionNodes)
            throw Limit(path, "Expression depth or function node limit exceeded.");
        var fields = new Fields(element, path);
        string id = Identifier(fields["id"], path + "/id");
        string op = String(fields["op"], path + "/op");

        Expression Child(string key) => ReadExpression(fields[key], path + "/" + key, depth + 1, counts, external);
        switch (op)
        {
            case "const":
                fields.Require("id", "op", "type", "value");
                return new Constant(id, ReadValue(fields["value"], ReadType(fields["type"], path + "/type"), path + "/value"));
            case "arg":
                fields.Require("id", "op", "parameter");
                return new Argument(id, Identifier(fields["parameter"], path + "/parameter"));
            case "if":
                fields.Require("id", "op", "condition", "then", "else");
                return new Conditional(id, Child("condition"), Child("then"), Child("else"));
            case "call":
                fields.Require("id", "op", "function", "args");
                var args = Array(fields["args"], path + "/args", 0, AirFormat.MaxParameters)
                    .Select(item => ReadExpression(item.Element, item.Path, depth + 1, counts, external)).ToImmutableArray();
                return new Call(id, Identifier(fields["function"], path + "/function"), args);
            case "call_external" when external:
                fields.Require("id", "op", "reference", "api", "args");
                var operands = Array(fields["args"], path + "/args", 0, AirFormat.MaxParameters)
                    .Select(item => ReadExpression(item.Element, item.Path, depth + 1, counts, external)).ToImmutableArray();
                return new ExternalCall(id, Identifier(fields["reference"], path + "/reference"),
                    Identifier(fields["api"], path + "/api"), operands);
            case "add": case "sub": case "mul": case "eq": case "lt": case "le":
                fields.Require("id", "op", "left", "right");
                return new Binary(id, Enum.Parse<BinaryOperator>(op, ignoreCase: true), Child("left"), Child("right"));
            default:
                throw Invalid(path + "/op", "Unknown expression operator.");
        }
    }

    public static AirValue ReadValue(JsonElement element, AirType type, string path)
    {
        if (type == AirType.Bool && element.ValueKind is JsonValueKind.True or JsonValueKind.False)
            return AirValue.From(element.GetBoolean());
        if (type == AirType.I32 && element.ValueKind == JsonValueKind.Number &&
            element.GetRawText().All(c => c == '-' || char.IsAsciiDigit(c)) &&
            element.TryGetInt32(out int value))
            return AirValue.From(value);
        throw Invalid(path, "Value does not match bool or decimal i32 syntax.");
    }

    private static bool ReadFailures(JsonElement element, string path)
    {
        if (element.ValueKind != JsonValueKind.Array ||
            (element.GetArrayLength() != 0 &&
             (element.GetArrayLength() != 1 || String(element[0], path + "/0") != "overflow")))
            throw Invalid(path, "Expected [] or [\"overflow\"].");
        return element.GetArrayLength() == 1;
    }

    public static AirType ReadType(JsonElement element, string path) => String(element, path) switch
    {
        "i32" => AirType.I32,
        "bool" => AirType.Bool,
        _ => throw Invalid(path, "Unknown AIR type.")
    };

    public static string Identifier(JsonElement element, string path, bool exportName = false)
    {
        string value = String(element, path);
        if (!AirFormat.IsIdentifier(value, exportName))
            throw Invalid(path, "Invalid AIR identifier.");
        return value;
    }

    public static string String(JsonElement element, string path)
    {
        if (element.ValueKind == JsonValueKind.String)
        {
            try { return element.GetString()!; }
            catch (InvalidOperationException) { throw Invalid(path, "Invalid JSON string encoding."); }
        }
        throw Invalid(path, "Expected a JSON string.");
    }

    public static IEnumerable<(JsonElement Element, string Path)> Array(JsonElement element, string path, int min, int max)
    {
        if (element.ValueKind != JsonValueKind.Array)
            throw Invalid(path, "Expected a JSON array.");
        if (element.GetArrayLength() < min || element.GetArrayLength() > max)
            throw Limit(path, $"Expected between {min} and {max} items.");

        int index = 0;
        foreach (var item in element.EnumerateArray())
            yield return (item, path + "/" + index++);
    }

    public sealed class Fields
    {
        private readonly Dictionary<string, JsonElement> entries = new(StringComparer.Ordinal);
        private readonly string path;

        public Fields(JsonElement element, string path)
        {
            this.path = path;
            if (element.ValueKind != JsonValueKind.Object)
                throw Invalid(path, "Expected a JSON object.");

            foreach (var property in element.EnumerateObject())
            {
                string name;
                try { name = property.Name; }
                catch (InvalidOperationException) { throw Invalid(path, "Invalid JSON property name."); }
                if (!entries.TryAdd(name, property.Value))
                    throw Invalid(Pointer(name), "Duplicate JSON property.");
            }
        }

        private string Pointer(string key) => path + "/" + key.Replace("~", "~0").Replace("/", "~1");
        public JsonElement this[string key] => entries.TryGetValue(key, out var value)
            ? value
            : throw Invalid(Pointer(key), "Required property is missing.");

        public void Require(params string[] keys)
        {
            foreach (string key in keys)
                _ = this[key];
            foreach (string key in entries.Keys)
                if (!keys.Contains(key, StringComparer.Ordinal))
                    throw Invalid(Pointer(key), "Unknown JSON property.");
        }

        public bool Has(string key) => entries.ContainsKey(key);
    }

    private sealed class NodeCounts { public int Nodes; }
    private static AirException Invalid(string path, string message) => new("AIR1001", message, path);
    private static AirException Limit(string path, string message) => new("AIR1002", message, path);
}
