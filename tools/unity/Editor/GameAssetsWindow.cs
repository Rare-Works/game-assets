using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using Newtonsoft.Json.Linq;
using UnityEditor;
using UnityEngine;

namespace RareWorks.GameAssets
{
    /// <summary>Searches free art and puts it in the game.</summary>
    public class GameAssetsWindow : EditorWindow
    {
        static readonly (string label, string kind)[] Kinds =
        {
            ("Models", "model"), ("Surfaces", "texture"), ("Skies", "hdri"), ("Sprites", "sprite"), ("Tilesets", "tileset"), ("Backgrounds", "background"), ("UI", "ui"),
            ("Effects", "effect"), ("Sounds", "audio"), ("Voices", "voice"), ("Fonts", "font"), ("Animations", "animation"), ("Everything", ""),
        };
        static readonly string[] Labels = Kinds.Select(k => k.label).ToArray();
        static readonly string[] Colors = { "Any color", "Red", "Orange", "Yellow", "Green", "Turquoise", "Blue", "Purple", "Pink", "Brown", "Beige", "Gold", "White", "Gray", "Black" };
        const int PerPage = 12, Cell = 112;

        /// <summary>Asks the user: (question, yes) -> agreed. A test can answer in its place.</summary>
        public static Func<string, string, bool> Ask = (question, yes) => EditorUtility.DisplayDialog("Game Assets", question, yes, "Cancel");

        public int kind, color;
        public string words = "", slot = "";
        public bool credit, inScene = true;
        public string Says { get; private set; } = "";
        public bool Busy { get; private set; }
        public IReadOnlyList<Found> Rows => rows;
        public int Pictures => pictures.Count(p => p != null);

        List<Found> rows = new List<Found>();
        List<Texture2D> pictures = new List<Texture2D>();
        Found liked; // the piece that others should go with
        string[] asked = Array.Empty<string>(); // what the shown results were searched with
        int page = 1, chosen = -1;
        Vector2 scroll;
        GUIStyle cell;

        [MenuItem("Window/Game Assets")]
        public static void Open() => GetWindow<GameAssetsWindow>("Game Assets").minSize = new Vector2(250, 320);

        void OnEnable() => titleContent = new GUIContent("Game Assets");

        void OnDisable()
        {
            Tool.Stop();
            Clear();
        }

        void OnGUI()
        {
            cell ??= new GUIStyle(GUI.skin.button) { imagePosition = ImagePosition.ImageAbove, wordWrap = false, clipping = TextClipping.Clip, fontSize = 10 };
            var enter = Event.current.type == EventType.KeyDown && (Event.current.keyCode == KeyCode.Return || Event.current.keyCode == KeyCode.KeypadEnter) && GUI.GetNameOfFocusedControl() == "words";
            kind = EditorGUILayout.Popup(kind, Labels);
            GUI.SetNextControlName("words");
            words = EditorGUILayout.TextField(new GUIContent("", "Like barrel, or a stone bridge over a river"), words);
            color = EditorGUILayout.Popup(new GUIContent("", "Sorts the best matches by how much of this color they show"), color, Colors.Select(c => new GUIContent(c)).ToArray());
            credit = EditorGUILayout.ToggleLeft(new GUIContent("Also art that asks for credit", "CC-BY and OGA-BY: free, but your game has to name the maker"), credit);
            if (liked != null)
            {
                EditorGUILayout.BeginHorizontal();
                EditorGUILayout.LabelField($"Goes with {liked.title}", EditorStyles.wordWrappedLabel);
                using (new EditorGUI.DisabledScope(Busy))
                    if (GUILayout.Button(new GUIContent("X", "Search all art again"), GUILayout.Width(24)))
                        EditorApplication.delayCall += () => _ = AllAgain(); // a row that goes away in the middle of drawing breaks the window's layout
                EditorGUILayout.EndHorizontal();
            }
            using (new EditorGUI.DisabledScope(Busy))
                if (GUILayout.Button("Search") || enter && !Busy)
                    _ = Look(1);
            if (Says != "") EditorGUILayout.LabelField(Says, EditorStyles.wordWrappedLabel);
            Grid();
            if (rows.Count == PerPage)
                using (new EditorGUI.DisabledScope(Busy))
                    if (GUILayout.Button("More"))
                        _ = Look(page + 1);
            if (chosen >= 0 && chosen < rows.Count) Chosen(rows[chosen]);
            var allow = EditorGUILayout.ToggleLeft(new GUIContent("Let my AI agent work in this scene", "Your agent can then see what is in the open scene, add art from your game to it, and move or take out that art.\nUndo takes back each step. Off again when Unity starts anew."), Agent.Allowed);
            if (allow != Agent.Allowed) Agent.Allowed = allow;
        }

        void Chosen(Found a)
        {
            EditorGUILayout.LabelField($"{a.title} by {a.Maker}, {a.license}{(a.aiMade ? ", made with AI" : "")}{(a.isPack ? "\nA whole pack: open it to pick from it." : "")}", EditorStyles.wordWrappedLabel);
            if (!a.isPack)
            {
                using (new EditorGUI.DisabledScope(Busy))
                    if (GUILayout.Button(new GUIContent("Goes with it", "Show what goes with this one: its pack first, then the same maker and look")))
                        EditorApplication.delayCall += () => _ = MoreLikeIt();
                slot = EditorGUILayout.TextField(new GUIContent("Name in your game", "Like tree-oak"), slot);
                inScene = EditorGUILayout.ToggleLeft("Also put it in the open scene", inScene);
            }
            using (new EditorGUI.DisabledScope(Busy || !a.isPack && slot.Trim() == ""))
                if (GUILayout.Button(a.isPack ? "Open the pack" : "Put in game", GUILayout.Height(26)))
                    EditorApplication.delayCall += () => _ = Use(); // a question in the middle of drawing breaks the window's layout
        }

        void Grid()
        {
            scroll = EditorGUILayout.BeginScrollView(scroll, GUILayout.ExpandHeight(true));
            var across = Mathf.Max(1, (int)((position.width - 20) / Cell));
            for (var row = 0; row < rows.Count; row += across)
            {
                EditorGUILayout.BeginHorizontal();
                for (var n = row; n < Mathf.Min(row + across, rows.Count); n++)
                {
                    var a = rows[n];
                    var content = new GUIContent(a.title.Length > 17 ? a.title.Substring(0, 16) + "…" : a.title, n < pictures.Count ? pictures[n] : null, $"{a.title} by {a.Maker}, {a.license}\n{a.detail}");
                    if (GUILayout.Toggle(n == chosen, content, cell, GUILayout.Width(Cell - 4), GUILayout.Height(Cell + 10)) && n != chosen) Choose(n);
                }
                EditorGUILayout.EndHorizontal();
            }
            EditorGUILayout.EndScrollView();
        }

        public void Choose(int n)
        {
            chosen = n;
            slot = SlotOf(rows[n].title);
            GUI.FocusControl(null); // a field being edited would go on showing its old text
        }

        /// <summary>A name the tool accepts.</summary>
        public static string SlotOf(string title)
        {
            var name = Regex.Replace(title.ToLowerInvariant(), @"\.[a-z0-9]{3,4}$", "");
            name = Regex.Replace(name, "[^a-z0-9]+", "-");
            return (name.Length > 40 ? name.Substring(0, 40) : name).Trim('-');
        }

        void Clear()
        {
            foreach (var picture in pictures.Where(p => p != null)) DestroyImmediate(picture);
            pictures = new List<Texture2D>();
            rows = new List<Found>();
            chosen = -1;
        }

        async Task Work(string say, Func<Task> work)
        {
            if (Busy) return;
            Busy = true;
            Says = say;
            Repaint();
            try { await work(); }
            catch (ToolError e) { Says = e.Message; }
            catch (Exception e)
            {
                Says = e.Message;
                Debug.LogException(e);
            }
            Busy = false;
            if (this) Repaint();
        }

        /// <summary>pack: the id of a pack to open, instead of the words.</summary>
        public Task Look(int wanted, string pack = "") => Work("Searching...", async () =>
        {
            if (pack != "" || wanted == 1)
            {
                var only = Kinds[kind].kind;
                var ask = new List<string>(pack != "" ? new[] { "--pack", pack } : only != "" ? new[] { "--kind", only } : Array.Empty<string>());
                if (liked != null && pack == "") ask.AddRange(new[] { "--like", liked.id });
                if (color > 0 && pack == "") ask.AddRange(new[] { "--color", Colors[color] });
                ask.AddRange(new[] { "--limit", PerPage.ToString(), "--json", "--project", Tool.Project });
                if (credit) ask.Add("--credit");
                ask.AddRange(new[] { "--", pack != "" || words.Trim() == "" ? " " : words });
                asked = ask.ToArray();
            }
            var answer = Tool.Parsed(await Tool.Run(true, new[] { "search", "--page", wanted.ToString() }.Concat(asked).ToArray()));
            if (!this) return;
            Clear();
            page = wanted;
            scroll = Vector2.zero;
            rows = answer["assets"].ToObject<List<Found>>();
            if (rows.Count == 0)
            {
                Says = (page == 1 ? "Nothing found. Try one plain word." : "That was all.") + (answer["problems"].FirstOrDefault() is JToken why ? "\n" + why : "");
                return;
            }
            Says = "Getting the pictures...";
            Repaint();
            var shown = Tool.Parsed(await Tool.Run(true, new[] { "preview", "--each", Path.Combine(Path.GetTempPath(), "game-assets-unity"), "--" }.Concat(rows.Select(a => a.id)).ToArray()));
            if (!this) return;
            pictures = rows.Select(a => Picture((string)shown[a.id]?["picture"])).ToList();
            Says = "";
        });

        /// <summary>Shows what goes with the chosen asset. What the user types next is looked for the same way, until the X.</summary>
        public Task MoreLikeIt()
        {
            if (Busy || chosen < 0 || chosen >= rows.Count || rows[chosen].isPack) return Task.CompletedTask;
            liked = rows[chosen];
            words = ""; // no words: more of the same
            color = 0;
            kind = Mathf.Max(0, Array.FindIndex(Kinds, k => k.kind == liked.kind));
            GUI.FocusControl(null);
            return Look(1);
        }

        /// <summary>The words again, in all art.</summary>
        public Task AllAgain()
        {
            if (Busy) return Task.CompletedTask;
            liked = null;
            return Look(1);
        }

        static Texture2D Picture(string path)
        {
            if (string.IsNullOrEmpty(path) || !File.Exists(path)) return null;
            var picture = new Texture2D(2, 2) { hideFlags = HideFlags.HideAndDontSave };
            if (picture.LoadImage(File.ReadAllBytes(path))) return picture;
            DestroyImmediate(picture);
            return null;
        }

        /// <summary>Opens the chosen pack, or puts the chosen asset in the game.</summary>
        public Task Use()
        {
            if (Busy || chosen < 0 || chosen >= rows.Count) return Task.CompletedTask;
            var a = rows[chosen];
            if (a.isPack) return Look(1, a.id);
            var name = slot.Trim();
            var game = Tool.Listed();
            var used = (game["assets"] as JObject)?[name];
            if (used != null && !Ask($"{name} is already {used["title"]} by {used["author"]}. If you swap it, it is kept on this computer, and asset_restore can put it back.", "Swap it")) return Task.CompletedTask;
            var pay = a.asksCredit && !((bool?)game["style"]?["credit"] ?? false);
            if (pay && !Ask($"{a.author} asks for credit ({a.license}). Your game then has to show the line in ASSET_CREDITS.md. This allows such art in this game from now on.", "I will credit them")) return Task.CompletedTask;
            return Work($"Getting {a.title}...", async () =>
            {
                var args = new List<string> { "place", "--project", Tool.Project };
                if (string.IsNullOrEmpty((string)game["style"]?["engine"])) args.AddRange(new[] { "--engine", "unity" });
                if (used != null) args.Add("--replace");
                if (pay) args.Add("--credit");
                args.AddRange(new[] { "--", a.id, name });
                var selected = Selection.gameObjects;
                var users = used != null ? InScene.Users(Tool.Files(name)) : new List<UnityEngine.Object>();
                await Tool.Run(false, args.ToArray());
                AssetDatabase.Refresh();
                var files = Tool.Files(name);
                var main = InScene.Main(a.kind, files);
                Says = $"{name} is in your game: {main ?? files.FirstOrDefault()}";
                if (main == null) return;
                EditorGUIUtility.PingObject(AssetDatabase.LoadMainAssetAtPath(main));
                Undo.IncrementCurrentGroup(); // a step of its own, not part of what the user did meanwhile
                if (InScene.Swap(users, main, a.look)) Says += "\nThe one in your scene is the new one now.";
                else if (inScene && !EditorApplication.isPlaying) Says += "\n" + InScene.Put(a, name, main, selected);
            });
        }
    }
}
