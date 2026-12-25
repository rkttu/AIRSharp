namespace AIRSharp;

internal sealed class StagedOutput : IDisposable
{
    public string Destination { get; }
    public string DirectoryPath { get; }

    public StagedOutput(string destination)
    {
        Destination = Path.GetFullPath(destination);
        string? parent = Path.GetDirectoryName(Destination);
        if (parent is null || Directory.Exists(Destination) || File.Exists(Destination))
            throw new AirException("AIR4003", "The output directory must be new.");
        DirectoryPath = Path.Combine(parent, ".air-stage-" + Guid.NewGuid().ToString("N"));
        try { Directory.CreateDirectory(DirectoryPath); }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            throw new AirException("AIR4003", "The output staging directory could not be created.");
        }
    }

    public void Publish()
    {
        try { Directory.Move(DirectoryPath, Destination); }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            throw new AirException("AIR4003", $"The verified output directory could not be published locally (0x{error.HResult:x8}).");
        }
    }

    public void Dispose()
    {
        if (!Directory.Exists(DirectoryPath))
            return;
        try { Directory.Delete(DirectoryPath, recursive: true); }
        catch (IOException) { /* A held staging file is never a published result. */ }
        catch (UnauthorizedAccessException) { }
    }
}
