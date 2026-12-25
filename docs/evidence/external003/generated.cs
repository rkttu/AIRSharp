namespace AIRSharp.Generated;

public static class AirExports
{
    public static int Total(int arg0)
    {
        int v0 = global::@Company.@Billing.@Fees.@FeePolicy.@Apply(arg0);
        return v0;
    }

    public static bool Waived(bool arg0, int arg1)
    {
        bool v0 = global::@Company.@Billing.@Fees.@FeePolicy.@IsWaived(arg0, arg1);
        return v0;
    }

    public static int OverflowCheck(int arg0)
    {
        int v0 = global::@Company.@Billing.@Fees.@FeePolicy.@OverflowCheck(arg0);
        return v0;
    }

}
