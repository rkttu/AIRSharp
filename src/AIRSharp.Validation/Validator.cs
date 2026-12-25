using System.Collections.Immutable;

namespace AIRSharp;

public sealed class ValidatedModule
{
    public AirModule Module { get; }
    public ImmutableDictionary<string, AirFunction> Functions { get; }
    public ImmutableDictionary<(string Reference, string Api), ExternalMethod> ExternalMethods { get; }
    private readonly ImmutableDictionary<(string Function, string Node), AirType> types;

    internal ValidatedModule(AirModule module, ImmutableDictionary<string, AirFunction> functions,
        ImmutableDictionary<(string, string), AirType> types,
        ImmutableDictionary<(string, string), ExternalMethod> externalMethods)
    {
        Module = module;
        Functions = functions;
        this.types = types;
        ExternalMethods = externalMethods;
    }

    public AirType TypeOf(string function, Expression expression) => types[(function, expression.Id)];
}

// Only the validation assembly can construct a backend input.
public sealed class ApprovedModule
{
    public ValidatedModule Validated { get; }
    public ApprovedContract Contract { get; }

    internal ApprovedModule(ValidatedModule validated, ApprovedContract contract) =>
        (Validated, Contract) = (validated, contract);
}

public static class Validator
{
    private sealed record Edge(string Target, string Location, string Node);
    private sealed record FunctionState(AirFunction Function, string Path)
    {
        public List<Edge> Calls { get; } = [];
        public HashSet<string> Nodes { get; } = new(StringComparer.Ordinal);
        public bool LocalOverflow { get; set; }
        public int NodeCount { get; set; }
        public int VisitState { get; set; }
        public bool InferredOverflow { get; set; }
    }

    public static ValidatedModule Validate(AirModule module,
        ImmutableDictionary<(string Reference, string Api), ExternalMethod>? approvedMethods = null)
    {
        if (!AirFormat.IsIdentifier(module.Id))
            throw Error("AIR1001", "Invalid module identifier.", "/moduleId");
        if (module.Functions.IsDefaultOrEmpty || module.Functions.Length > AirFormat.MaxFunctions)
            throw Error("AIR1002", "Invalid module function count.", "/functions");
        var byId = new Dictionary<string, FunctionState>(StringComparer.Ordinal);
        var names = new HashSet<string>(StringComparer.Ordinal);
        var types = ImmutableDictionary.CreateBuilder<(string, string), AirType>();
        var references = module.References.ToHashSet(StringComparer.Ordinal);
        var available = approvedMethods ?? ImmutableDictionary<(string, string), ExternalMethod>.Empty;
        if (references.Count != module.References.Length ||
            references.Any(reference => !available.Keys.Any(key => key.Reference == reference)))
            throw Error("AIR3004", "Reference alias is duplicate or absent from the trusted manifest.", "/references");
        var external = available.Where(pair => references.Contains(pair.Key.Reference)).ToImmutableDictionary();
        for (int index = 0; index < module.Functions.Length; index++)
        {
            var function = module.Functions[index];
            string path = "/functions/" + index;
            CheckSignature(function.Signature, path);
            if (!byId.TryAdd(function.Signature.Id, new(function, path)))
                throw Error("AIR2002", "Duplicate function ID.", path + "/id", function.Signature.Id);
            if (!names.Add(function.Signature.Name))
                throw Error("AIR2002", "Duplicate export name.", path + "/name", function.Signature.Id);
        }

        int moduleNodes = 0;
        foreach (var state in byId.Values)
        {
            var signature = state.Function.Signature;
            var parameters = new Dictionary<string, AirType>(StringComparer.Ordinal);
            for (int index = 0; index < signature.Parameters.Length; index++)
            {
                var parameter = signature.Parameters[index];
                if (!parameters.TryAdd(parameter.Id, parameter.Type))
                    throw Error("AIR2002", "Duplicate parameter ID.", state.Path + $"/parameters/{index}/id", signature.Id);
            }

            string bodyPath = state.Path + "/body";
            AirType type = Visit(state.Function.Body, bodyPath, state, parameters, byId, types, external, 1);
            moduleNodes += state.NodeCount;
            if (moduleNodes > AirFormat.MaxModuleNodes)
                throw Error("AIR1002", "Module expression node limit exceeded.", bodyPath, signature.Id);
            if (type != signature.Returns)
                throw Error("AIR2001", "Function body type does not match return type.", bodyPath,
                    signature.Id, state.Function.Body.Id);
        }

        foreach (var state in byId.Values)
            InferOverflow(state, byId);
        foreach (var state in byId.Values)
            if (state.InferredOverflow && !state.Function.DeclaresOverflow)
                throw Error("AIR3003", "Inferred overflow is missing from the failure declaration.",
                    state.Path + "/failures", state.Function.Signature.Id);

        return new(module, byId.ToImmutableDictionary(pair => pair.Key, pair => pair.Value.Function,
            StringComparer.Ordinal), types.ToImmutable(), external);
    }

    public static ApprovedModule Approve(ValidatedModule validated, ApprovedContract contract)
    {
        if (validated.Module.Id != contract.ModuleId)
            throw Error("AIR3002", "Module ID differs from the approved contract.", "/moduleId");

        var approved = new Dictionary<string, ApprovedFunction>(StringComparer.Ordinal);
        if (contract.Functions.IsDefaultOrEmpty || contract.Functions.Length > AirFormat.MaxFunctions)
            throw Error("AIR3002", "Invalid approved function count.", "/functions");
        foreach (var function in contract.Functions)
            if (!approved.TryAdd(function.Signature.Id, function))
                throw Error("AIR3002", "Duplicate approved function ID.", "/functions", function.Signature.Id);

        if (approved.Count != validated.Functions.Count)
            throw Error("AIR3002", "Function set differs from the approved contract.", "/functions");

        for (int index = 0; index < validated.Module.Functions.Length; index++)
        {
            var function = validated.Module.Functions[index];
            string id = function.Signature.Id;
            string path = "/functions/" + index;
            if (!approved.TryGetValue(id, out var expected) || !function.Signature.Matches(expected.Signature))
                throw Error("AIR3002", "Function signature differs from the approved contract.", path, id);
            if (function.DeclaresOverflow && !expected.AllowsOverflow)
                throw Error("AIR3003", "Declared overflow is not approved.", path + "/failures", id);
        }
        return new(validated, contract);
    }

    private static AirType Visit(Expression expression, string path, FunctionState state,
        Dictionary<string, AirType> parameters, Dictionary<string, FunctionState> functions,
        ImmutableDictionary<(string, string), AirType>.Builder types,
        ImmutableDictionary<(string, string), ExternalMethod> external, int depth)
    {
        string functionId = state.Function.Signature.Id;
        if (depth > AirFormat.MaxExpressionDepth || ++state.NodeCount > AirFormat.MaxFunctionNodes)
            throw Error("AIR1002", "Expression depth or function node limit exceeded.", path, functionId);
        if (!AirFormat.IsIdentifier(expression.Id))
            throw Error("AIR1001", "Invalid expression identifier.", path + "/id", functionId);
        if (!state.Nodes.Add(expression.Id))
            throw Error("AIR2002", "Duplicate expression ID.", path + "/id", functionId, expression.Id);

        AirType Child(Expression child, string location) =>
            Visit(child, path + location, state, parameters, functions, types, external, depth + 1);
        AirException TypeError(string message, string location = "") =>
            Error("AIR2001", message, path + location, functionId, expression.Id);

        AirType result;
        switch (expression)
        {
            case Constant constant:
                result = constant.Value.Type;
                break;
            case Argument argument:
                if (!parameters.TryGetValue(argument.ParameterId, out result))
                    throw Error("AIR2002", "Unknown parameter.", path + "/parameter", functionId, expression.Id);
                break;
            case Binary binary:
                if (!Enum.IsDefined(binary.Operator))
                    throw Error("AIR1001", "Unknown binary operator.", path + "/op", functionId, expression.Id);
                AirType left = Child(binary.Left, "/left");
                AirType right = Child(binary.Right, "/right");
                if (left != right || (binary.Operator != BinaryOperator.Eq && left != AirType.I32))
                    throw TypeError("Operand types are incompatible with this operator.");
                bool arithmetic = binary.Operator is BinaryOperator.Add or BinaryOperator.Sub or BinaryOperator.Mul;
                state.LocalOverflow |= arithmetic;
                result = arithmetic ? AirType.I32 : AirType.Bool;
                break;
            case Conditional conditional:
                if (Child(conditional.Condition, "/condition") != AirType.Bool)
                    throw TypeError("Condition must have type bool.", "/condition");
                result = Child(conditional.Then, "/then");
                if (Child(conditional.Else, "/else") != result)
                    throw TypeError("Conditional branches must have the same type.", "/else");
                break;
            case Call call:
                if (!AirFormat.IsIdentifier(call.FunctionId) || !functions.TryGetValue(call.FunctionId, out var target))
                    throw Error("AIR2002", "Unknown internal function.", path + "/function", functionId, expression.Id);
                var signature = target.Function.Signature;
                if (call.Arguments.IsDefault || signature.Parameters.Length != call.Arguments.Length)
                    throw TypeError("Incorrect call arity.", "/args");
                for (int index = 0; index < call.Arguments.Length; index++)
                    if (Child(call.Arguments[index], "/args/" + index) != signature.Parameters[index].Type)
                        throw TypeError("Incorrect call argument type.", "/args/" + index);
                state.Calls.Add(new(call.FunctionId, path + "/function", call.Id));
                result = signature.Returns;
                break;
            case ExternalCall call:
                if (!external.TryGetValue((call.Reference, call.Api), out var method))
                    throw Error("AIR3004", "The external call is not approved.", path, functionId, call.Id);
                if (call.Arguments.IsDefault || method.Parameters.Length != call.Arguments.Length)
                    throw TypeError("Incorrect external call arity.", "/args");
                for (int index = 0; index < call.Arguments.Length; index++)
                    if (Child(call.Arguments[index], "/args/" + index) != method.Parameters[index])
                        throw TypeError("Incorrect external call argument type.", "/args/" + index);
                state.LocalOverflow |= method.AllowsOverflow;
                result = method.Returns;
                break;
            default:
                throw Error("AIR1001", "Unknown expression.", path, functionId, expression.Id);
        }
        types.Add((functionId, expression.Id), result);
        return result;
    }

    private static void CheckSignature(Signature signature, string path)
    {
        if (!AirFormat.IsIdentifier(signature.Id))
            throw Error("AIR1001", "Invalid function identifier.", path + "/id");
        if (!AirFormat.IsIdentifier(signature.Name, exportName: true))
            throw Error("AIR1001", "Invalid function export name.", path + "/name", signature.Id);
        if (!Enum.IsDefined(signature.Returns))
            throw Error("AIR1001", "Invalid function return type.", path + "/returns", signature.Id);
        if (signature.Parameters.IsDefault || signature.Parameters.Length > AirFormat.MaxParameters)
            throw Error("AIR1002", "Invalid function parameter count.", path + "/parameters", signature.Id);
        for (int index = 0; index < signature.Parameters.Length; index++)
        {
            var parameter = signature.Parameters[index];
            if (!AirFormat.IsIdentifier(parameter.Id) || !Enum.IsDefined(parameter.Type))
                throw Error("AIR1001", "Invalid parameter identifier or type.", path + "/parameters/" + index, signature.Id);
        }
    }

    private static void InferOverflow(FunctionState state, Dictionary<string, FunctionState> byId)
    {
        if (state.VisitState == 2)
            return;
        state.VisitState = 1;
        state.InferredOverflow = state.LocalOverflow;
        foreach (var edge in state.Calls)
        {
            var target = byId[edge.Target];
            if (target.VisitState == 1)
                throw Error("AIR2003", "Recursive call graph.", edge.Location, state.Function.Signature.Id, edge.Node);
            InferOverflow(target, byId);
            state.InferredOverflow |= target.InferredOverflow;
        }
        state.VisitState = 2;
    }

    private static AirException Error(string code, string message, string path, string? functionId = null,
        string? nodeId = null) => new(code, message, path, functionId, nodeId);
}
