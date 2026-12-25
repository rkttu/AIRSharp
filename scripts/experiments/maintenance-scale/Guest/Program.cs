using System.Reflection;
using System.Runtime.Loader;
using System.Text.Json;

if (!OperatingSystem.IsLinux() || args is not ["/work/module.dll", "batch", var payload] ||
    Environment.GetEnvironmentVariable("AIRSHARP_SANDBOX") != "1")
    return 1;

var status = File.ReadAllLines("/proc/self/status");
if (!status.Any(line => line.StartsWith("Uid:", StringComparison.Ordinal) &&
        line.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries).Skip(1).All(uid => uid == "65534")) ||
    !status.Contains("NoNewPrivs:\t1") ||
    !status.Any(line => line.StartsWith("CapEff:", StringComparison.Ordinal) && line[7..].Trim().All(c => c == '0')))
    return 1;

using var request = JsonDocument.Parse(Convert.FromBase64String(payload));
if (request.RootElement.GetArrayLength() is < 1 or > 96)
    return 1;
var module = AssemblyLoadContext.Default.LoadFromAssemblyPath("/work/module.dll");
var methods = module.GetType("AIRSharp.Generated.AirExports", throwOnError: true)!
    .GetMethods(BindingFlags.Public | BindingFlags.Static | BindingFlags.DeclaredOnly)
    .ToDictionary(m => m.Name, StringComparer.Ordinal);
var outputs = new List<object>();
foreach (var row in request.RootElement.EnumerateArray())
{
    string method = row.GetProperty("method").GetString()!;
    object[] values = row.GetProperty("args").EnumerateArray().Select(element =>
        element.ValueKind is JsonValueKind.True or JsonValueKind.False
            ? (object)element.GetBoolean() : element.GetInt32()).ToArray();
    try
    {
        outputs.Add(method == "$quote" ? Quote(values) : new { value = Call(method, values) });
    }
    catch (TargetInvocationException e) when (e.InnerException is OverflowException)
    {
        outputs.Add(new { failure = "overflow" });
    }
    catch (OverflowException)
    {
        outputs.Add(new { failure = "overflow" });
    }
}

Console.WriteLine(JsonSerializer.Serialize(outputs));
return 0;

object Call(string method, params object[] values) => methods[method].Invoke(null, values)!;
int Int(string method, params object[] values) => (int)Call(method, values);

object Quote(object[] values)
{
    int price = (int)values[0], quantity = (int)values[1], tier = (int)values[2];
    bool coupon = (bool)values[3];
    int line = Int("Line", price, quantity);
    int subtotal = Int("Accumulate", 0, line);
    int rate = Int("Rate", tier);
    int discount = checked(Int("DiscountNumerator", subtotal, rate) + 50) / 100;
    int discounted = Int("Subtract", subtotal, discount);
    int credit = Int("Coupon", discounted, coupon);
    int net = Int("Subtract", discounted, credit);
    int shipping = Int("Shipping", net);
    int vat = checked(Int("VatNumerator", net, shipping) + 50) / 100;
    int total = Int("Total", net, shipping, vat);
    return new { line, subtotal, rate, discount, coupon = credit, shipping, vat, total };
}
