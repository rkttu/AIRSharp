namespace Company.Billing.Rates;

public static class RateRules
{
    public static int AddFee(int amount) => checked(amount + 1500);
}
