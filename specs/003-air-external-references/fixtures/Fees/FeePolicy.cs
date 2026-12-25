using Company.Billing.Rates;

namespace Company.Billing.Fees;

public static class FeePolicy
{
    public static int Apply(int amount) => amount < 50_000 ? RateRules.AddFee(amount) : amount;

    public static int Apply(bool waive) => waive ? 0 : 1500;

    public static bool IsWaived(bool enabled, int amount) => enabled ? amount >= 50_000 : false;

    public static int OverflowCheck(int amount) => RateRules.AddFee(amount);
}
