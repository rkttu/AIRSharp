using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

namespace AIRSharp.Experiment;

internal static class DirectCSharp
{
    public static string Check(string text, ApprovedFunction contract)
    {
        var options = new CSharpParseOptions(LanguageVersion.CSharp14);
        var member = SyntaxFactory.ParseMemberDeclaration(text, options: options, consumeFullText: true);
        if (member is not MethodDeclarationSyntax method ||
            member.GetDiagnostics().Any(diagnostic => diagnostic.Severity == DiagnosticSeverity.Error))
            throw Fault("CS1001", "Expected one raw C# method declaration.");

        var signature = contract.Signature;
        if (method.AttributeLists.Count != 0 || method.ContainsDirectives || method.TypeParameterList is not null ||
            method.ExplicitInterfaceSpecifier is not null || method.ConstraintClauses.Count != 0 ||
            !method.Modifiers.Select(modifier => modifier.Kind()).SequenceEqual([SyntaxKind.PublicKeyword, SyntaxKind.StaticKeyword]) ||
            method.Identifier.Text != signature.Name || method.ReturnType is not PredefinedTypeSyntax result ||
            result.Keyword.Kind() != TypeKind(signature.Returns) ||
            method.ParameterList.Parameters.Count != signature.Parameters.Length)
            throw Fault("CS2001", "The C# signature or declaration differs from the contract.");

        for (int index = 0; index < signature.Parameters.Length; index++)
        {
            var supplied = method.ParameterList.Parameters[index];
            var expected = signature.Parameters[index];
            if (supplied.Identifier.Text != expected.Id || supplied.AttributeLists.Count != 0 ||
                supplied.Modifiers.Count != 0 || supplied.Default is not null ||
                supplied.Type is not PredefinedTypeSyntax type || type.Keyword.Kind() != TypeKind(expected.Type))
                throw Fault("CS2001", "The C# parameter list differs from the contract.");
        }

        ExpressionSyntax? expression = method.ExpressionBody?.Expression;
        if (method.Body is { Statements: [ReturnStatementSyntax statement] })
            expression = statement.Expression;
        if (expression is null)
            throw Fault("CS2002", "Expected a single expression body or return expression.");
        var names = signature.Parameters.Select(p => p.Id).ToHashSet(StringComparer.Ordinal);
        CheckExpression(expression, names, contract.AllowsOverflow, false);

        return "namespace AIRSharp.Generated;\npublic static class AirExports\n{\n" + text + "\n}\n";
    }

    private static void CheckExpression(ExpressionSyntax node, HashSet<string> names, bool allowOverflow, bool checkedArithmetic)
    {
        switch (node)
        {
            case IdentifierNameSyntax name when names.Contains(name.Identifier.Text):
            case LiteralExpressionSyntax literal when literal.Token.Value is int ||
                literal.IsKind(SyntaxKind.TrueLiteralExpression) || literal.IsKind(SyntaxKind.FalseLiteralExpression):
                return;
            case ParenthesizedExpressionSyntax group:
                CheckExpression(group.Expression, names, allowOverflow, checkedArithmetic);
                return;
            case ConditionalExpressionSyntax branch:
                CheckExpression(branch.Condition, names, allowOverflow, checkedArithmetic);
                CheckExpression(branch.WhenTrue, names, allowOverflow, checkedArithmetic);
                CheckExpression(branch.WhenFalse, names, allowOverflow, checkedArithmetic);
                return;
            case CheckedExpressionSyntax check when check.IsKind(SyntaxKind.CheckedExpression):
                CheckExpression(check.Expression, names, allowOverflow, true);
                return;
            case PrefixUnaryExpressionSyntax prefix when prefix.IsKind(SyntaxKind.UnaryMinusExpression) &&
                prefix.Operand is LiteralExpressionSyntax number &&
                (number.Token.Value is int or 2147483648U):
                return;
            case BinaryExpressionSyntax binary:
                var kind = binary.Kind();
                if (kind is SyntaxKind.AddExpression or SyntaxKind.SubtractExpression or SyntaxKind.MultiplyExpression)
                {
                    if (!allowOverflow || !checkedArithmetic)
                        throw Fault("CS2002", "Arithmetic must be explicitly checked and allowed by the contract.");
                }
                else if (kind is not (SyntaxKind.EqualsExpression or SyntaxKind.NotEqualsExpression or
                    SyntaxKind.LessThanExpression or SyntaxKind.LessThanOrEqualExpression or
                    SyntaxKind.GreaterThanExpression or SyntaxKind.GreaterThanOrEqualExpression))
                    throw Fault("CS2002", "This binary operation is outside the paired study.");
                CheckExpression(binary.Left, names, allowOverflow, checkedArithmetic);
                CheckExpression(binary.Right, names, allowOverflow, checkedArithmetic);
                return;
            default:
                throw Fault("CS2002", "The C# expression is outside the closed pure subset.");
        }
    }

    private static SyntaxKind TypeKind(AirType type) => type == AirType.Bool ? SyntaxKind.BoolKeyword : SyntaxKind.IntKeyword;
    private static StudyException Fault(string code, string message) => new(code, message);
}
