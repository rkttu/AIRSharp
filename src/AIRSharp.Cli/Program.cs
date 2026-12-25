using System.Text.Json;
using System.Text.Json.Serialization;

namespace AIRSharp;

internal static class Program
{
    private static readonly JsonSerializerOptions Json = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
        DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull
    };

    internal static readonly JsonSerializerOptions IndentedJson = new(Json)
    {
        WriteIndented = true,
        DefaultIgnoreCondition = JsonIgnoreCondition.Never
    };

    private const string Help = """
        air validate <candidate> --contract <file> --approved-sha256 <hash> [--json]
        air build <candidate> --contract <file> --approved-sha256 <hash> --backend <csharp|cil|wasm> --out <new-dir> [--json]
        air compare --before <candidate> --after <candidate> [--before-contract <file> --after-contract <file>] [--json]
        air conformance <candidate> --contract <file> --approved-sha256 <hash> --cases <file> --approved-cases-sha256 <hash> --out <new-dir> [--json]
        air conformance-external <candidate> --contract <file> --approved-sha256 <hash> --external-contract <file> --approved-external-sha256 <hash> --assets <dir> --cases <file> --approved-cases-sha256 <hash> --out <new-dir> [--json]
        air conformance-wasm <candidate> --contract <file> --approved-sha256 <hash> --cases <file> --approved-cases-sha256 <hash> --out <new-dir> [--compare-with <cil|reference>] [--json]
        """;

    public static int Main(string[] args)
    {
        if (args is ["--help"] or ["-h"])
        {
            Console.WriteLine(Help);
            return 0;
        }

        try
        {
            var command = Arguments.Parse(args);
            object result;
            switch (command.Name)
            {
                case "compare":
                    result = Compare(command);
                    break;
                case "validate":
                    result = Validate(command.CheckedInput());
                    break;
                case "build":
                    string backend = command.Required("--backend");
                    if (backend is not ("csharp" or "cil" or "wasm"))
                        throw Usage("Backend must be csharp, cil, or wasm.");
                    var input = command.CheckedInput();
                    string output = command.Required("--out");
                    result = backend == "wasm" ? WasmCommand.Build(input, output) : BuildCommand.Run(input, backend, output);
                    break;
                case "conformance":
                    result = ConformanceCommand.Run(command.CheckedInput(), command.Required("--cases"),
                        command.Optional("--approved-cases-sha256"), command.Required("--out"));
                    break;
                case "conformance-external":
                    var external = ExternalApproval.Read(command.Required("--external-contract"),
                        command.Required("--approved-external-sha256"), command.Required("--assets"));
                    result = ExternalConformance.Run(command.CheckedInput(external), external, command.Required("--cases"),
                        command.Required("--approved-cases-sha256"), command.Required("--out"));
                    break;
                case "conformance-wasm":
                    string comparison = command.Optional("--compare-with") ?? "cil";
                    if (comparison is not ("cil" or "reference"))
                        throw Usage("Wasm comparison must be cil or reference.");
                    result = WasmCommand.Conformance(command.CheckedInput(), command.Required("--cases"),
                        command.Required("--approved-cases-sha256"), command.Required("--out"), comparison == "cil");
                    break;
                default:
                    throw Usage("Unknown command. See air --help.");
            }
            Console.WriteLine(JsonSerializer.Serialize(result, command.Compact ? Json : IndentedJson));
            return 0;
        }
        catch (AirException error)
        {
            Console.WriteLine(JsonSerializer.Serialize(new { status = "error", diagnostics = new[] { error.Diagnostic } }, Json));
            return error.ExitStatus;
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or ArgumentException or
                                      JsonException or InvalidOperationException)
        {
            Console.WriteLine(JsonSerializer.Serialize(new
            {
                status = "error",
                diagnostics = new[] { new Diagnostic("AIR4001", "The requested operation failed before publication.", "") }
            }, Json));
            return 4;
        }
    }

    private static object Validate(CheckedInput input) => new
    {
        status = "ok",
        diagnostics = Array.Empty<Diagnostic>(),
        ir = input.Hashes,
        contract = new { input.ContractRawSha256, input.ContractCanonicalSha256, input.ExpectedSha256 }
    };

    private sealed record Change(string FunctionId, List<string> Kinds);

    private static object Compare(Arguments command)
    {
        var (before, oldHashes) = Input.Module(command.Required("--before"));
        var (after, newHashes) = Input.Module(command.Required("--after"));
        var changes = new List<Change>();
        foreach (string id in before.Functions.Keys.Union(after.Functions.Keys).Order(StringComparer.Ordinal))
        {
            var kinds = new List<string>();
            if (!before.Functions.TryGetValue(id, out var oldFunction))
                kinds.Add("added");
            else if (!after.Functions.TryGetValue(id, out var newFunction))
                kinds.Add("removed");
            else
            {
                if (!oldFunction.Signature.Matches(newFunction.Signature))
                    kinds.Add("signature");
                if (oldHashes.Bodies[id] != newHashes.Bodies[id])
                    kinds.Add("body");
                if (oldFunction.DeclaresOverflow != newFunction.DeclaresOverflow)
                    kinds.Add("declaration");
            }
            if (kinds.Count > 0)
                changes.Add(new(id, kinds));
        }

        string? oldContract = command.Optional("--before-contract");
        string? newContract = command.Optional("--after-contract");
        if ((oldContract is null) != (newContract is null))
            throw Usage("Pass both contract paths when comparing contracts.");
        object? contracts = null;
        if (oldContract is not null)
        {
            var first = JsonInput.ReadContract(Input.Read(oldContract, "AIR1001"));
            var second = JsonInput.ReadContract(Input.Read(newContract!, "AIR1001"));
            string oldHash = AirFormat.Hash(CanonicalJson.Contract(first));
            string newHash = AirFormat.Hash(CanonicalJson.Contract(second));
            contracts = new { before = oldHash, after = newHash, changed = oldHash != newHash };
        }

        return new
        {
            status = "ok",
            before = oldHashes,
            after = newHashes,
            moduleIdChanged = before.Module.Id != after.Module.Id,
            contracts,
            changes
        };
    }

    private static AirException Usage(string message) => new("AIR1001", message);

    private sealed class Arguments(string name)
    {
        private static readonly string[] ApprovalOptions = ["--contract", "--approved-sha256"];
        private readonly Dictionary<string, string> values = new(StringComparer.Ordinal);
        private string? candidate;
        public string Name { get; } = name;
        public bool Compact { get; private set; }

        public static Arguments Parse(string[] args)
        {
            if (args.Length == 0)
                throw Usage("A command is required. See air --help.");
            var command = new Arguments(args[0]);
            string[] allowed = command.Name switch
            {
                "validate" => ApprovalOptions,
                "build" => [.. ApprovalOptions, "--backend", "--out"],
                "compare" => ["--before", "--after", "--before-contract", "--after-contract"],
                "conformance" => [.. ApprovalOptions, "--cases", "--approved-cases-sha256", "--out"],
                "conformance-wasm" => [.. ApprovalOptions, "--cases", "--approved-cases-sha256", "--out", "--compare-with"],
                "conformance-external" => [.. ApprovalOptions, "--cases", "--approved-cases-sha256", "--out",
                    "--external-contract", "--approved-external-sha256", "--assets"],
                _ => throw Usage("Unknown command. See air --help.")
            };

            int index = 1;
            if (command.Name != "compare")
            {
                if (args.Length < 2 || args[1].StartsWith("--", StringComparison.Ordinal))
                    throw Usage("Candidate path is required.");
                command.candidate = args[index++];
            }
            while (index < args.Length)
            {
                string key = args[index++];
                if (key == "--json" && !command.Compact)
                {
                    command.Compact = true;
                    continue;
                }
                if (!allowed.Contains(key, StringComparer.Ordinal) || index == args.Length ||
                    args[index].StartsWith("--", StringComparison.Ordinal) || !command.values.TryAdd(key, args[index++]))
                    throw Usage("Unknown, duplicate, or missing option value. See air --help.");
            }
            return command;
        }

        public string Required(string name) => Optional(name) ?? throw Usage($"Option {name} is required.");
        public string? Optional(string name) => values.GetValueOrDefault(name);
        public CheckedInput CheckedInput(ExternalApproval? external = null) =>
            Input.WithContract(candidate!, Required("--contract"), Optional("--approved-sha256"), external);
    }
}
