// refresh-data.exe: double-click to refresh the dashboard data.
// It runs "python run.py extract" as the Windows account that starts it, so that account needs FRESHSERVICE_API_KEY.
// Build with tools\build-refresh-exe.cmd (the C# 5 compiler that ships with Windows; nothing to install).
using System;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;

static class RefreshData
{
    // The machine-wide install that schedule-extract.cmd uses, for accounts without python on PATH.
    const string FallbackPython = @"C:\Program Files\Python313\python.exe";

    [DllImport("kernel32.dll")]
    static extern uint GetConsoleProcessList(uint[] processList, uint processCount);

    static int Main(string[] args)
    {
        int code = Run(args);
        // A double-clicked exe owns its console window, which would close before the result can be read.
        bool ownWindow = GetConsoleProcessList(new uint[2], 2) == 1;
        if (ownWindow && Environment.UserInteractive && !Console.IsInputRedirected)
        {
            Console.WriteLine();
            Console.WriteLine("Press any key to close this window.");
            Console.ReadKey(true);
        }
        return code;
    }

    static int Run(string[] args)
    {
        bool full = args.Length == 1 && args[0] == "--full";
        if (args.Length > 0 && !full)
        {
            Console.Error.WriteLine("Usage: refresh-data.exe [--full]");
            Console.Error.WriteLine("  --full   list every ticket again instead of only the changed ones (slow)");
            return 2;
        }

        string tools = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
        string project = Path.GetDirectoryName(tools);
        string script = project == null ? null : Path.Combine(project, "run.py");
        if (script == null || !File.Exists(script))
        {
            Console.Error.WriteLine("run.py was not found in " + (project ?? tools) + ".");
            Console.Error.WriteLine("This exe must stay in the project's tools folder, and the folder must be on the");
            Console.Error.WriteLine("dashboard branch (check the current branch in GitHub Desktop).");
            return 2;
        }

        string arguments = "\"" + script + "\" extract" + (full ? " --full" : "");
        Console.WriteLine("Refreshing the De-Millimanize dashboard data (python run.py extract" + (full ? " --full" : "") + ")...");
        Console.WriteLine();

        int? code = Start("python", arguments);
        if (code == null && File.Exists(FallbackPython))
            code = Start(FallbackPython, arguments);
        if (code == null)
        {
            Console.Error.WriteLine("Python was not found on PATH or at " + FallbackPython + ".");
            return 2;
        }

        Console.WriteLine();
        if (code == 0)
            Console.WriteLine("Done. Click Refresh in Power BI to load the new data.");
        else
            Console.Error.WriteLine("The refresh did not finish successfully (exit code " + code + "). The messages above say why.");
        return code.Value;
    }

    // Returns the exit code, or null when the program could not be started.
    static int? Start(string program, string arguments)
    {
        ProcessStartInfo info = new ProcessStartInfo(program, arguments);
        info.UseShellExecute = false;
        try
        {
            using (Process process = Process.Start(info))
            {
                process.WaitForExit();
                return process.ExitCode;
            }
        }
        catch (Win32Exception)
        {
            return null;
        }
    }
}
