using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEditor;
using UnityEngine;

namespace RareWorks.GameAssets
{
    /// <summary>One asset as the tool describes it.</summary>
    public class Found
    {
        public string id, title, kind, author, site, license, look, detail;
        [JsonProperty("asks_credit")] public bool asksCredit;
        [JsonProperty("ai_made")] public bool aiMade;
        [JsonProperty("is_pack")] public bool isPack;
        public string Maker => string.IsNullOrEmpty(site) ? author : $"{author} on {site}";
    }

    public class ToolError : Exception
    {
        public ToolError(string message) : base(message) { }
    }

    /// <summary>Runs the game-assets command line beside the editor, so licenses are checked and credits are written the same way everywhere.</summary>
    public static class Tool
    {
        const string Needs = "0.34.0"; // the first version that opens a pack for a program
        const string Command = "GameAssets.Command"; // an editor preference: the path of the game-assets program. Empty: uvx game-assets
        static Process running; // a search. Placing is not in here: that has to finish its files

        public static string Project => Directory.GetParent(Application.dataPath).FullName;

        [InitializeOnLoadMethod]
        static void StopWithEditor()
        {
            AssemblyReloadEvents.beforeAssemblyReload += Stop;
            EditorApplication.quitting += Stop;
        }

        /// <summary>[program, ...arguments] that starts game-assets, or null when uv is not installed.</summary>
        static string[] Start()
        {
            var own = EditorPrefs.GetString(Command, "").Trim();
            if (own != "") return own.Split('\n');
            var windows = Application.platform == RuntimePlatform.WindowsEditor;
            var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            var folders = (Environment.GetEnvironmentVariable("PATH") ?? "").Split(Path.PathSeparator).Where(f => f != "").Select(f => f.Trim('"'))
                .Concat(new[] { Path.Combine(home, ".local", "bin"), Path.Combine(home, ".cargo", "bin"), "/opt/homebrew/bin", "/usr/local/bin" }); // an editor started from a menu often has a short PATH
            var uvx = folders.Select(f => f + "/" + (windows ? "uvx.exe" : "uvx")).FirstOrDefault(File.Exists);
            return uvx == null ? null : new[] { uvx, "--from", "game-assets>=" + Needs, "game-assets" };
        }

        public static async Task<string> Run(bool stoppable, params string[] args)
        {
            var start = Start() ?? throw new ToolError("Install uv first: docs.astral.sh/uv. Then start Unity again.");
            var info = new ProcessStartInfo(start[0])
            {
                UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true,
                StandardOutputEncoding = System.Text.Encoding.UTF8, StandardErrorEncoding = System.Text.Encoding.UTF8,
            };
            info.EnvironmentVariables["PYTHONUTF8"] = "1";
            foreach (var arg in start.Skip(1).Concat(args)) info.ArgumentList.Add(arg);
            Process process;
            try { process = Process.Start(info); }
            catch (Exception e) { throw new ToolError("game-assets could not be started: " + e.Message); }
            if (stoppable) running = process;
            try
            {
                var text = process.StandardOutput.ReadToEndAsync(); // both at once: a program stops when nobody empties one of them
                var wrong = process.StandardError.ReadToEndAsync();
                await Task.WhenAll(text, wrong);
                await Task.Run(() => process.WaitForExit());
                if (process.ExitCode == 0) return text.Result;
                var last = (wrong.Result.Trim() == "" ? text.Result : wrong.Result).Trim().Split('\n').Last().Trim();
                throw new ToolError(last == "" ? "game-assets stopped." : last.Length > 300 ? last.Substring(0, 300) : last);
            }
            finally
            {
                if (running == process) running = null;
                process.Dispose();
            }
        }

        /// <summary>The one line of JSON in an answer; uvx may have printed that it installed something.</summary>
        public static JObject Parsed(string text)
        {
            foreach (var line in text.Split('\n'))
                if (line.StartsWith("{"))
                    return JObject.Parse(line);
            throw new ToolError("game-assets gave an answer this window can't read. Is it up to date?");
        }

        /// <summary>uvx starts the tool as a program of its own, and that one has to end too.</summary>
        public static void Stop()
        {
            var process = running;
            running = null;
            try
            {
                if (process == null || process.HasExited) return;
                var stop = Application.platform == RuntimePlatform.WindowsEditor ? new ProcessStartInfo("taskkill", $"/pid {process.Id} /t /f") : new ProcessStartInfo("kill", process.Id.ToString());
                stop.UseShellExecute = false;
                stop.CreateNoWindow = true;
                Process.Start(stop)?.Dispose();
            }
            catch (Exception) { } // it ended by itself just now
        }

        /// <summary>What the game's list says now.</summary>
        public static JObject Listed()
        {
            var path = Path.Combine(Project, "game-assets.json");
            return File.Exists(path) ? JObject.Parse(File.ReadAllText(path)) : new JObject();
        }

        /// <summary>The files of a slot, as paths Unity knows.</summary>
        public static List<string> Files(string slot) => ((Listed()["assets"] as JObject)?[slot]?["files"] as JObject)?.Properties().Select(p => p.Name).ToList() ?? new List<string>();
    }
}
