using System.Diagnostics;
using System.Globalization;
using System.Reflection;
using System.Runtime.Loader;
using System.Security.Cryptography;
using System.Text.Json;

var directory = AppContext.BaseDirectory;
string variant = File.ReadAllText(Path.Combine(directory, "variant.txt")).Trim();
int port = int.TryParse(Environment.GetEnvironmentVariable("AIRSHARP_QUOTE_PORT"), out int customPort)
    ? customPort : variant == "conversation" ? 8741 : 8742;
string address = $"http://127.0.0.1:{port}";
var builder = WebApplication.CreateBuilder(new WebApplicationOptions { ContentRootPath = directory, Args = [] });
builder.WebHost.UseUrls(address);
builder.WebHost.ConfigureKestrel(options => options.Limits.MaxRequestBodySize = 64 * 1024);
builder.Logging.ClearProviders();
var app = builder.Build();
var json = new JsonSerializerOptions(JsonSerializerDefaults.Web);
string storage = Environment.GetEnvironmentVariable("AIRSHARP_QUOTE_DATA") ??
    Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "AIRSharp", "Quotes", variant);
Directory.CreateDirectory(storage);
var store = new QuoteStore(storage, json);
var calculation = new PriceEngine(directory);
QuoteInput sample = JsonSerializer.Deserialize<QuoteInput>(File.ReadAllBytes(Path.Combine(directory, "sample.json")), json)!;

app.Use(async (context, next) =>
{
    context.Response.Headers.ContentSecurityPolicy =
        "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'";
    context.Response.Headers["X-Content-Type-Options"] = "nosniff";
    if (context.Request.Path.StartsWithSegments("/api"))
        context.Response.Headers.CacheControl = "no-store";
    try
    {
        await next(context);
    }
    catch (QuoteProblem problem)
    {
        context.Response.StatusCode = StatusCodes.Status400BadRequest;
        await context.Response.WriteAsJsonAsync(new { error = problem.Message });
    }
    catch (OverflowException)
    {
        context.Response.StatusCode = StatusCodes.Status400BadRequest;
        await context.Response.WriteAsJsonAsync(new { error = "계산 금액이 허용 범위를 초과했습니다." });
    }
});
app.UseStaticFiles();
app.MapGet("/", () =>
{
    string html = File.ReadAllText(Path.Combine(directory, "wwwroot", "index.html"));
    int bottom = html.LastIndexOf("</body>", StringComparison.OrdinalIgnoreCase);
    const string controls = "<script src=\"/host-controls.js\" defer></script>";
    return Results.Content(bottom >= 0 ? html.Insert(bottom, controls) : html + controls, "text/html; charset=utf-8");
});
app.MapPost("/api/stop", (HttpContext context) =>
{
    if (context.Request.Headers["X-Quote-Host"].ToString() != "request-stop")
        return Results.StatusCode(StatusCodes.Status403Forbidden);
    context.Response.OnCompleted(() =>
    {
        app.Lifetime.StopApplication();
        return Task.CompletedTask;
    });
    return Results.Ok(new { closed = true });
});
app.MapGet("/api/sample", () => sample);
app.MapPost("/api/calculate", (QuoteInput input) => calculation.Calculate(input));
app.MapGet("/api/quotes", () => store.List());
app.MapGet("/api/quotes/{id:guid}", (Guid id) =>
    store.Load(id) is { } quote ? Results.Ok(quote) : Results.NotFound(new { error = "견적서를 찾을 수 없습니다." }));
app.MapPost("/api/quotes", (QuoteInput input) => store.Save(input, calculation.Calculate(input)));

if (OperatingSystem.IsWindows() && Environment.GetEnvironmentVariable("AIRSHARP_QUOTE_NO_BROWSER") != "1")
    app.Lifetime.ApplicationStarted.Register(() =>
        Process.Start(new ProcessStartInfo(address) { UseShellExecute = true }));
app.Run();

internal sealed record Item(string Description, int UnitPrice, int Quantity);
internal sealed record QuoteInput(string Supplier, string Customer, string Number, string IssuedOn,
    string ValidUntil, int Tier, bool Coupon, int Policy, Item[] Items, Guid? ParentId);
internal sealed record Amounts(int[] Lines, int Subtotal, int Rate, int Discount, int CouponDiscount,
    int Net, int Shipping, int Vat, int Total, int Policy);
internal sealed record SavedQuote(Guid Id, int Revision, DateTimeOffset SavedAt, QuoteInput Input, Amounts Amounts);
internal sealed class QuoteProblem(string message) : Exception(message);

internal sealed class QuoteStore(string directory, JsonSerializerOptions json)
{
    private readonly object sync = new();

    private string PathFor(Guid id) => Path.Combine(directory, id.ToString("N") + ".json");

    public SavedQuote? Load(Guid id)
    {
        string path = PathFor(id);
        return File.Exists(path) ? JsonSerializer.Deserialize<SavedQuote>(File.ReadAllBytes(path), json) : null;
    }

    public SavedQuote[] List() => Directory.EnumerateFiles(directory, "*.json")
        .Select(Path.GetFileNameWithoutExtension)
        .Select(name => Guid.TryParseExact(name, "N", out var parsed) ? Load(parsed) : null)
        .OfType<SavedQuote>().OrderByDescending(quote => quote.SavedAt).ToArray();

    public SavedQuote Save(QuoteInput input, Amounts amounts)
    {
        lock (sync)
        {
            var previous = input.ParentId is { } parent ? Load(parent) ??
                throw new QuoteProblem("수정할 이전 발행본을 찾을 수 없습니다.") : null;
            if (previous is not null && input.Number != previous.Input.Number)
                throw new QuoteProblem("수정본의 견적번호는 이전 발행본과 같아야 합니다.");

            var siblings = List().Where(quote => quote.Input.Number == input.Number).ToArray();
            if (previous is null && siblings.Length > 0)
                throw new QuoteProblem("이미 사용한 견적번호입니다. 새 번호를 입력해 주세요.");
            int revision = siblings.Length == 0 ? 1 : siblings.Max(q => q.Revision) + 1;
            var quote = new SavedQuote(Guid.NewGuid(), revision, DateTimeOffset.UtcNow, input, amounts);
            string path = PathFor(quote.Id);
            string pending = path + ".pending";
            File.WriteAllBytes(pending, JsonSerializer.SerializeToUtf8Bytes(quote, json));
            File.Move(pending, path);
            return quote;
        }
    }
}

internal sealed class PriceEngine(string root)
{
    private const int MaximumAmount = 100_000_000;
    private readonly Exports[] policies = Directory.Exists(Path.Combine(root, "pricing", "v3"))
        ? [new(root, 1), new(root, 2), new(root, 3)]
        : [new(root, 1), new(root, 2)];

    private void Validate(QuoteInput input)
    {
        static bool Name(string? text, int limit) => !string.IsNullOrWhiteSpace(text) && text.Length <= limit;
        if (!Name(input.Supplier, 100) || !Name(input.Customer, 100) || !Name(input.Number, 64))
            throw new QuoteProblem("공급자, 거래처와 견적번호를 입력해 주세요.");
        if (!DateOnly.TryParseExact(input.IssuedOn, "yyyy-MM-dd", CultureInfo.InvariantCulture, DateTimeStyles.None, out var issued)
            || !DateOnly.TryParseExact(input.ValidUntil, "yyyy-MM-dd", CultureInfo.InvariantCulture, DateTimeStyles.None, out var valid)
            || valid < issued)
            throw new QuoteProblem("유효기간은 발행일 이후 날짜로 입력해 주세요.");
        if (input.Tier is < 0 or > 2 || input.Policy < 1 || input.Policy > policies.Length)
            throw new QuoteProblem("할인 등급 또는 가격 정책을 확인해 주세요.");
        if (input.Items is not { Length: >= 1 and <= 50 } || input.Items.Any(item => item is null ||
            !Name(item.Description, 140) || item.Quantity is < 1 or > 1000 || item.UnitPrice is < 1 or > MaximumAmount))
            throw new QuoteProblem("품목명과 단가, 1에서 1,000 사이의 수량을 확인해 주세요.");
    }

    public Amounts Calculate(QuoteInput input)
    {
        Validate(input);
        var air = policies[input.Policy - 1];
        int subtotal = 0;
        var lines = new int[input.Items.Length];
        for (int index = 0; index < lines.Length; index++)
        {
            var item = input.Items[index];
            lines[index] = air.Call("Line", item.UnitPrice, item.Quantity);
            subtotal = air.Call("Accumulate", subtotal, lines[index]);
            if (subtotal > MaximumAmount)
                throw new QuoteProblem("견적 품목의 합계는 1억 원까지 입력할 수 있습니다.");
        }

        int rate = air.Call("Rate", input.Tier);
        int discount = Round(air.Call("DiscountNumerator", subtotal, rate));
        int memberNet = air.Call("Subtract", subtotal, discount);
        int coupon = air.Call("Coupon", memberNet, input.Coupon);
        int net = air.Call("Subtract", memberNet, coupon);
        int shipping = air.Call("Shipping", net);
        int vat = Round(air.Call("VatNumerator", net, shipping));
        int total = air.Call("Total", net, shipping, vat);
        return new(lines, subtotal, rate, discount, coupon, net, shipping, vat, total, input.Policy);
    }

    private static int Round(int numerator) => checked(numerator + 50) / 100;

    private sealed class Exports
    {
        private readonly Dictionary<string, MethodInfo> methods;

        public Exports(string root, int policy)
        {
            string directory = Path.Combine(root, "pricing", $"v{policy}");
            byte[] bytes = File.ReadAllBytes(Path.Combine(directory, "module.dll"));
            string hash = Convert.ToHexStringLower(SHA256.HashData(bytes));
            if (hash != File.ReadAllText(Path.Combine(directory, "module.sha256")).Trim())
                throw new InvalidOperationException($"AIR pricing policy {policy} has an unexpected hash.");
            var context = new AssemblyLoadContext($"quote-policy-{policy}", isCollectible: false);
            using var image = new MemoryStream(bytes, writable: false);
            var assembly = context.LoadFromStream(image);
            methods = assembly.GetType("AIRSharp.Generated.AirExports", throwOnError: true)!
                .GetMethods(BindingFlags.Public | BindingFlags.Static | BindingFlags.DeclaredOnly)
                .ToDictionary(method => method.Name, StringComparer.Ordinal);
        }

        public int Call(string method, params object[] arguments)
        {
            try
            {
                return (int)methods[method].Invoke(null, arguments)!;
            }
            catch (TargetInvocationException error) when (error.InnerException is OverflowException overflow)
            {
                throw new OverflowException(overflow.Message, overflow);
            }
        }
    }
}
