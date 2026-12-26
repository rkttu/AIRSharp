using System.Text.RegularExpressions;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

foreach (string path in args)
{
    var source = File.ReadAllText(path);
    var expression = SyntaxFactory.ParseExpression(source, consumeFullText: true);
    if (source.Length > 1536 || expression.ContainsDiagnostics ||
        expression.DescendantTrivia().Any(t => !t.IsKind(SyntaxKind.WhitespaceTrivia)) ||
        !Allowed(expression, 1))
    {
        Console.Error.WriteLine("C# expression is outside the approved scalar grammar.");
        return 1;
    }
}
return args.Length == 2 ? 0 : 2;

static bool Allowed(ExpressionSyntax node, int depth) => depth <= 32 && node switch
{
    IdentifierNameSyntax id => id.Identifier.Text is "a" or "b" or "flag" or "issued",
    LiteralExpressionSyntax value => value.Kind() is SyntaxKind.TrueLiteralExpression or SyntaxKind.FalseLiteralExpression ||
        value.IsKind(SyntaxKind.NumericLiteralExpression) && value.Token.Value is int &&
        Regex.IsMatch(value.Token.Text, @"^(0|[1-9][0-9]{0,9})$"),
    PrefixUnaryExpressionSyntax negative when negative.IsKind(SyntaxKind.UnaryMinusExpression) =>
        negative.Operand is LiteralExpressionSyntax literal &&
        literal.IsKind(SyntaxKind.NumericLiteralExpression) &&
        (literal.Token.Text == "2147483648" || Allowed(literal, depth + 1)),
    PrefixUnaryExpressionSyntax negation => negation.IsKind(SyntaxKind.LogicalNotExpression) &&
        Allowed(negation.Operand, depth + 1),
    ParenthesizedExpressionSyntax wrapper => Allowed(wrapper.Expression, depth + 1),
    CheckedExpressionSyntax guarded => guarded.IsKind(SyntaxKind.CheckedExpression) && Allowed(guarded.Expression, depth + 1),
    ConditionalExpressionSyntax choice => Allowed(choice.Condition, depth + 1) &&
        Allowed(choice.WhenTrue, depth + 1) && Allowed(choice.WhenFalse, depth + 1),
    BinaryExpressionSyntax binary => (binary.Kind() is SyntaxKind.AddExpression or SyntaxKind.SubtractExpression or
        SyntaxKind.MultiplyExpression or SyntaxKind.EqualsExpression or SyntaxKind.NotEqualsExpression or
        SyntaxKind.LessThanExpression or SyntaxKind.LessThanOrEqualExpression or SyntaxKind.GreaterThanExpression or
        SyntaxKind.GreaterThanOrEqualExpression or SyntaxKind.LogicalAndExpression or SyntaxKind.LogicalOrExpression) &&
        Allowed(binary.Left, depth + 1) && Allowed(binary.Right, depth + 1),
    _ => false
};
