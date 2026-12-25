using System.Collections.Immutable;
using System.Globalization;
using System.Security.Cryptography;

namespace AIRSharp;

public enum AirType { I32, Bool }

public readonly record struct AirValue
{
    public AirType Type { get; }
    private int Raw { get; }

    private AirValue(AirType type, int raw) => (Type, Raw) = (type, raw);

    public static AirValue From(int value) => new(AirType.I32, value);
    public static AirValue From(bool value) => new(AirType.Bool, value ? 1 : 0);
    public int Integer => Type == AirType.I32 ? Raw : throw new InvalidOperationException();
    public bool Boolean => Type == AirType.Bool ? Raw != 0 : throw new InvalidOperationException();
    public override string ToString() => Type == AirType.Bool
        ? (Boolean ? "true" : "false")
        : Integer.ToString(CultureInfo.InvariantCulture);
}

public enum BinaryOperator { Add, Sub, Mul, Eq, Lt, Le }
public abstract record Expression(string Id);
public sealed record Constant(string Id, AirValue Value) : Expression(Id);
public sealed record Argument(string Id, string ParameterId) : Expression(Id);
public sealed record Binary(string Id, BinaryOperator Operator, Expression Left, Expression Right) : Expression(Id);
public sealed record Conditional(string Id, Expression Condition, Expression Then, Expression Else) : Expression(Id);
public sealed record Call(string Id, string FunctionId, ImmutableArray<Expression> Arguments) : Expression(Id);
public sealed record ExternalCall(string Id, string Reference, string Api, ImmutableArray<Expression> Arguments)
    : Expression(Id);

public sealed record ExternalMethod(string Assembly, string Type, string Member, ImmutableArray<AirType> Parameters,
    AirType Returns, bool AllowsOverflow);

public sealed record Parameter(string Id, AirType Type);
public sealed record Signature(string Id, string Name, ImmutableArray<Parameter> Parameters, AirType Returns)
{
    public bool Matches(Signature other) =>
        Id == other.Id && Name == other.Name && Returns == other.Returns &&
        Parameters.SequenceEqual(other.Parameters);
}

public sealed record AirFunction(Signature Signature, bool DeclaresOverflow, Expression Body);
public sealed record AirModule(string Id, ImmutableArray<AirFunction> Functions)
{
    public ImmutableArray<string> References { get; init; } = [];
}
public sealed record ApprovedFunction(Signature Signature, bool AllowsOverflow);
public sealed record ApprovedContract(string ModuleId, ImmutableArray<ApprovedFunction> Functions);

public static class AirFormat
{
    public const string Version = "0.1";
    public const int DocumentBytes = 256 * 1024;
    public const int MaxFunctions = 64;
    public const int MaxParameters = 16;
    public const int MaxExpressionDepth = 32;
    public const int MaxFunctionNodes = 512;
    public const int MaxModuleNodes = 4096;
    public const int EvaluationBudget = 100_000;
    public const string ExportNamespace = "AIRSharp.Generated";
    public const string ExportType = "AirExports";

    public static bool IsIdentifier(string? value, bool exportName = false)
    {
        if (value is not { Length: >= 1 and <= 64 })
            return false;
        return exportName
            ? char.IsAsciiLetterUpper(value[0]) && value != ExportType && value.All(char.IsAsciiLetterOrDigit)
            : char.IsAsciiLetterLower(value[0]) &&
              value.All(c => char.IsAsciiLetterLower(c) || char.IsAsciiDigit(c) || c == '_');
    }

    public static string Hash(ReadOnlySpan<byte> bytes) => Convert.ToHexStringLower(SHA256.HashData(bytes));

    public static void VerifyExpectedHash(ReadOnlySpan<byte> bytes, string? expected, string path)
    {
        if (expected is not { Length: 64 } ||
            !expected.All(c => c is >= '0' and <= '9' or >= 'a' and <= 'f') ||
            Hash(bytes) != expected)
            throw new AirException("AIR3001", "The trusted SHA-256 is missing, malformed, or does not match.", path);
    }
}

public sealed record Diagnostic(string Code, string Message, string Path, string? FunctionId = null, string? NodeId = null)
{
    public string Severity => "error";
}

public sealed class AirException(string code, string message, string path = "", string? functionId = null,
    string? nodeId = null) : Exception(message)
{
    public Diagnostic Diagnostic { get; } = new(code, message, path, functionId, nodeId);

    public int ExitStatus => code[3] switch
    {
        '1' or '2' => 2,
        '3' => 3,
        '4' => 4,
        _ => 5
    };
}
