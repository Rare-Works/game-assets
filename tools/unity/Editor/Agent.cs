using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;
using Object = UnityEngine.Object;

namespace RareWorks.GameAssets
{
    /// <summary>Lets the user's AI agent put art in the open scene, while the user allows it. The agent's game-assets server writes a question as a small file
    /// in ~/.game-assets/editors/unity-(number), and the answer goes back the same way: nothing listens on the network.
    /// It can look at the scene, add art that is already in the game, and move or take out what this tool put there. It runs no code of the agent.</summary>
    public static class Agent
    {
        const string Key = "GameAssets.Agent"; // lives until Unity closes, also when scripts are compiled again
        const double Beat = 1.5; // seconds between signs of life
        const int Most = 200; // things in one answer
        static readonly string[] Models = { ".fbx", ".glb", ".gltf", ".obj", ".dae", ".blend" };
        static double next, beat;

        static string Box => Path.Combine(Environment.GetEnvironmentVariable("GAME_ASSETS_HOME") is string own && own != "" ? own
            : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".game-assets"), "editors", "unity-" + System.Diagnostics.Process.GetCurrentProcess().Id);

        public static bool Allowed
        {
            get => SessionState.GetBool(Key, false);
            set
            {
                if (value) Directory.CreateDirectory(Box);
                else Leave();
                SessionState.SetBool(Key, value);
                beat = 0;
            }
        }

        [InitializeOnLoadMethod]
        static void Begin()
        {
            EditorApplication.update += Tick;
            EditorApplication.quitting += Leave;
        }

        static void Leave()
        {
            if (Directory.Exists(Box)) Directory.Delete(Box, true);
        }

        static void Tick()
        {
            if (EditorApplication.timeSinceStartup < next) return;
            next = EditorApplication.timeSinceStartup + 0.2;
            if (!Allowed) return;
            try
            {
                if (EditorApplication.timeSinceStartup >= beat)
                {
                    beat = EditorApplication.timeSinceStartup + Beat;
                    Directory.CreateDirectory(Box);
                    Write("open.json", new JObject { ["project"] = Tool.Project, ["editor"] = "unity" });
                }
                if (EditorApplication.isCompiling || EditorApplication.isUpdating) return;
                var asked = Directory.GetFiles(Box, "*.ask").OrderBy(f => f, StringComparer.Ordinal).FirstOrDefault(); // the oldest first
                if (asked != null) Take(asked);
            }
            catch (IOException) { } // the server had the file open just now; the next round gets it
        }

        static void Take(string asked)
        {
            var taken = Path.ChangeExtension(asked, ".taken");
            File.Move(asked, taken);
            JObject answer;
            try { answer = Answer(JObject.Parse(File.ReadAllText(taken))); }
            catch (ToolError e) { answer = new JObject { ["error"] = e.Message }; }
            catch (Exception e)
            {
                Debug.LogException(e);
                answer = new JObject { ["error"] = "The panel in Unity stopped at this: " + e.Message };
            }
            File.Delete(taken);
            Write(Path.GetFileNameWithoutExtension(asked) + ".answer", answer);
            if (answer["says"] != null) TellUser(answer);
        }

        /// <summary>In one go, so nobody reads half a file.</summary>
        static void Write(string file, JObject what)
        {
            var path = Path.Combine(Box, file);
            File.WriteAllText(path + ".new", what.ToString(Newtonsoft.Json.Formatting.None));
            if (File.Exists(path)) File.Replace(path + ".new", path, null);
            else File.Move(path + ".new", path);
        }

        static JObject Answer(JObject question)
        {
            if (EditorApplication.isPlayingOrWillChangePlaymode) throw new ToolError("The game is running in Unity. Ask the user to stop it first: what changes now is lost when it stops.");
            switch ((string)question["do"])
            {
                case "look": return Look(question);
                case "add": return Add(question);
                case "change": return Change(question);
                default: throw new ToolError("The panel in Unity doesn't know how to do that. Is it up to date?");
            }
        }

        /// <summary>Says what happened over the scene and over the window the user is in, which may be another one.</summary>
        static void TellUser(JObject answer)
        {
            string Numbers(JToken v, string between) => string.Join(between, v.Select(n => ((float)n).ToString("0.##", System.Globalization.CultureInfo.InvariantCulture)));
            var things = (JArray)answer["things"];
            var said = new List<string> { "Your agent: " + ((string)answer["says"]).TrimEnd(':').Replace(", not saved yet", "").Split(new[] { ". " }, StringSplitOptions.None)[0] };
            foreach (var row in things.Take(3)) said.Add($"{row["name"]} at {Numbers(row["at"], ", ")}" + (row["size"] != null ? $", size {Numbers(row["size"], " x ")}" : ""));
            if (things.Count > 3) said.Add($"and {things.Count - 3} more");
            Debug.Log(string.Join("; ", said)); // stays in the Console, and in the bar at the bottom until something newer comes
            foreach (var window in new[] { SceneView.lastActiveSceneView, EditorWindow.focusedWindow }.Where(w => w != null).Distinct())
            {
                window.ShowNotification(new GUIContent(string.Join("\n", said)), 8);
                window.Repaint();
            }
        }

        // Looking

        static JObject Look(JObject question)
        {
            var all = Things();
            var words = question["find"].Select(w => (string)w).ToArray();
            var named = all.Where(t => words.Length == 0 || words.Any(NameOf(t).ToLowerInvariant().Contains)).ToList();
            var stage = PrefabStageUtility.GetCurrentPrefabStage();
            var scene = stage != null ? stage.assetPath : SceneManager.GetActiveScene().path;
            var slots = Slots();
            var copies = new JObject(); // of each slot, also of what no longer fits in things
            foreach (var slot in named.Select(t => SlotOf(t.gameObject, slots)).Where(s => s != null)) copies[slot] = ((int?)copies[slot] ?? 0) + 1;
            var answer = new JObject
            {
                ["slots"] = copies, ["scene"] = scene == "" ? "not saved yet" : scene, ["count"] = named.Count, ["things"] = Rows(named.Take(Most)),
                ["space"] = Deep(all) ? "3D, in metres, y is up, a model's front is usually +z." : "2D, in units, y goes up.",
            };
            if (!(bool)question["picture"]) return answer;
            var around = (string)question["around"];
            var path = Path.Combine(Box, $"picture-{DateTime.Now.Ticks}.png");
            if (Shoot(all, around == "" ? null : Named(all, around), path)) answer["picture"] = path;
            return answer;
        }

        /// <summary>Everything worth naming. A model is one thing, whatever it is made of.</summary>
        static List<Transform> Things()
        {
            var found = new List<Transform>();
            void Walk(Transform thing)
            {
                if ((thing.hideFlags & HideFlags.HideInHierarchy) != 0) return;
                found.Add(thing);
                if (!IsModel(thing.gameObject))
                    foreach (Transform child in thing) Walk(child);
            }
            var stage = PrefabStageUtility.GetCurrentPrefabStage();
            var roots = stage != null ? new[] { stage.prefabContentsRoot }
                : SceneManager.GetActiveScene().GetRootGameObjects(); // with several scenes open, the one new things go in
            foreach (var root in roots) Walk(root.transform);
            return found;
        }

        static string Source(GameObject thing) => PrefabUtility.IsAnyPrefabInstanceRoot(thing) ? PrefabUtility.GetPrefabAssetPathOfNearestInstanceRoot(thing) : "";

        static bool IsModel(GameObject thing) => Models.Contains(Path.GetExtension(Source(thing)).ToLowerInvariant());

        /// <summary>Its path in the hierarchy. Unity lets several things have one name: those get a number.</summary>
        static string NameOf(Transform thing)
        {
            var beside = thing.parent != null ? thing.parent.Cast<Transform>() : thing.gameObject.scene.GetRootGameObjects().Select(o => o.transform);
            var same = beside.TakeWhile(t => t != thing).Count(t => t.name == thing.name);
            return (thing.parent != null ? NameOf(thing.parent) + "/" : "") + thing.name + (same > 0 ? $"#{same + 1}" : "");
        }

        static Transform Named(IEnumerable<Transform> all, string name)
        {
            var found = all.Where(t => NameOf(t) == name).Take(2).ToArray();
            if (found.Length == 0) throw new ToolError($"There is no {name} in the scene. scene_look lists the names.");
            return found.Length == 1 ? found[0] : throw new ToolError($"Two things in the scene go by {name}. Ask the user to give one another name. Nothing was changed.");
        }

        static bool Deep(IEnumerable<Transform> all) => EditorSettings.defaultBehaviorMode == EditorBehaviorMode.Mode3D || all.Any(t => t.GetComponentInChildren<MeshRenderer>() != null || t.GetComponentInChildren<SkinnedMeshRenderer>() != null);

        /// <summary>The space a thing takes up in the scene, or null.</summary>
        static Bounds? Whole(Transform thing)
        {
            var parts = (IsModel(thing.gameObject) ? thing.GetComponentsInChildren<Renderer>() : thing.GetComponents<Renderer>()).Where(r => !(r is ParticleSystemRenderer)).ToArray();
            if (parts.Length == 0) return null;
            var box = parts[0].bounds;
            foreach (var part in parts) box.Encapsulate(part.bounds);
            return box;
        }

        /// <summary>Where it is: a model by the middle of its bottom, a picture by its middle.</summary>
        static Vector3 Stands(Transform thing) =>
            !(Whole(thing) is Bounds box) ? thing.position : thing.GetComponent<SpriteRenderer>() != null ? box.center : new Vector3(box.center.x, box.min.y, box.center.z);

        /// <summary>The turn and size a model comes with from its maker's program. What the agent says goes on top of it.</summary>
        static (Quaternion turn, Vector3 size) Own(Transform thing)
        {
            var made = IsModel(thing.gameObject) ? AssetDatabase.LoadAssetAtPath<GameObject>(Source(thing.gameObject)) : null;
            return made == null ? (Quaternion.identity, Vector3.one) : (made.transform.localRotation, made.transform.localScale);
        }

        static JArray Rows(IEnumerable<Transform> things)
        {
            var slots = Slots();
            return new JArray(things.Select(t =>
            {
                var part = t.GetComponents<Component>().Where(c => c != null && !(c is Transform) && !(c is MeshFilter)).OrderBy(c => c is Renderer ? 0 : 1).FirstOrDefault(); // a mesh is a mesh, also with a collider on it
                var own = Own(t);
                var row = new JObject
                {
                    ["name"] = NameOf(t), ["what"] = IsModel(t.gameObject) ? "model" : part != null ? part.GetType().Name : "empty", ["at"] = List(Stands(t)),
                    ["turn"] = List((t.localRotation * Quaternion.Inverse(own.turn)).eulerAngles), ["scale"] = own.size.x == 0 ? 1 : t.localScale.x / own.size.x,
                };
                if (Whole(t) is Bounds box) row["size"] = List(box.size);
                if (SlotOf(t.gameObject, slots) is string slot) row["slot"] = slot;
                return row;
            }));
        }

        static JArray List(Vector3 v) => new JArray(v.x, v.y, v.z);

        /// <summary>Which slot each file of the game's art belongs to.</summary>
        static Dictionary<string, string> Slots()
        {
            var slots = new Dictionary<string, string>();
            foreach (var asset in (Tool.Listed()["assets"] as JObject)?.Properties() ?? Enumerable.Empty<JProperty>())
                foreach (var file in ((JObject)asset.Value["files"]).Properties()) slots[file.Name] = asset.Name;
            return slots;
        }

        static string SlotOf(GameObject thing, Dictionary<string, string> slots)
        {
            var shown = new[]
            {
                Source(thing), thing.TryGetComponent<SpriteRenderer>(out var picture) ? AssetDatabase.GetAssetPath(picture.sprite) : "", thing.TryGetComponent<AudioSource>(out var sound) ? AssetDatabase.GetAssetPath(sound.clip) : "",
            };
            return shown.Where(slots.ContainsKey).Select(f => slots[f]).FirstOrDefault();
        }

        /// <summary>A picture with a camera of its own: the user's view stays as it is.</summary>
        static bool Shoot(List<Transform> all, Transform around, string path)
        {
            var boxes = (around != null ? new List<Transform> { around } : all).Select(Whole).Where(b => b != null).Select(b => b.Value).ToList();
            if (boxes.Count == 0 && around != null) boxes.Add(new Bounds(around.position, Vector3.one * 2));
            if (boxes.Count == 0) return false;
            var box = boxes[0];
            foreach (var more in boxes) box.Encapsulate(more);
            const int width = 1024, height = 768;
            var far = Mathf.Max(box.extents.magnitude, 0.1f) * (around != null ? 2.5f : 1);
            var made = new GameObject("Game Assets camera") { hideFlags = HideFlags.HideAndDontSave };
            var target = RenderTexture.GetTemporary(width, height, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB);
            var before = RenderTexture.active;
            var picture = new Texture2D(width, height, TextureFormat.RGB24, false);
            try
            {
                var camera = made.AddComponent<Camera>();
                camera.enabled = false;
                camera.fieldOfView = 45;
                var deep = Deep(all);
                var from = deep ? new Vector3(0.5f, 0.6f, -1).normalized : Vector3.back;
                camera.transform.position = box.center + from * far / Mathf.Sin(22.5f * Mathf.Deg2Rad);
                camera.transform.LookAt(box.center);
                camera.nearClipPlane = far / 100;
                camera.farClipPlane = far * 100;
                camera.orthographic = !deep;
                camera.orthographicSize = Mathf.Max(box.extents.y, box.extents.x * height / width) * (around != null ? 2.5f : 1.05f);
                camera.clearFlags = deep && RenderSettings.skybox != null ? CameraClearFlags.Skybox : CameraClearFlags.SolidColor;
                camera.backgroundColor = new Color(0.3f, 0.3f, 0.3f);
                var stage = PrefabStageUtility.GetCurrentPrefabStage();
                if (stage != null) camera.scene = stage.scene;
                camera.targetTexture = target;
                camera.Render();
                RenderTexture.active = target;
                picture.ReadPixels(new Rect(0, 0, width, height), 0, 0);
                picture.Apply();
                File.WriteAllBytes(path, picture.EncodeToPNG());
                return true;
            }
            finally
            {
                RenderTexture.active = before;
                Object.DestroyImmediate(made);
                Object.DestroyImmediate(picture);
                RenderTexture.ReleaseTemporary(target);
            }
        }

        // Changing

        static JObject Add(JObject question)
        {
            var a = question["art"].ToObject<Found>();
            var slot = (string)question["art"]["slot"];
            var spots = (JArray)question["spots"];
            AssetDatabase.Refresh(); // Unity reads new files by itself only when the user comes back to its window
            var main = InScene.Main(a.kind, question["art"]["files"].Select(f => (string)f).ToList());
            var all = Things();
            var deep = Deep(all) || a.kind == "model" || a.kind == "animation";
            if (a.kind == "texture")
            {
                var meshes = question["on"].Select(n => Named(all, (string)n).gameObject).ToArray();
                if (meshes.Length == 0) throw new ToolError("Say in on which things get this surface.");
                if (meshes.FirstOrDefault(m => !m.TryGetComponent<MeshRenderer>(out _) && !m.TryGetComponent<SkinnedMeshRenderer>(out _)) is GameObject bare)
                    throw new ToolError($"{NameOf(bare.transform)} is not a mesh in this scene, so it can't get a surface. Nothing was changed.");
                Undo.IncrementCurrentGroup();
                if (main == null || InScene.Surface(AssetDatabase.LoadAssetAtPath<Material>(main), meshes) == "") throw new ToolError($"Unity can't read {slot} as a surface.");
                ShowUser(meshes.Select(m => m.transform).ToList());
                return Said($"The surface {slot} is on:", meshes.Select(m => m.transform));
            }
            if (a.kind == "hdri")
            {
                if (!deep) throw new ToolError("A sky doesn't show in a 2D scene. Nothing was added.");
                Undo.IncrementCurrentGroup();
                if (main == null || InScene.Sky(slot, main) == "") throw new ToolError($"Unity can't read {slot} as a sky.");
                return Said($"{slot} is the sky of the scene.", Enumerable.Empty<Transform>());
            }
            var sound = a.kind == "audio" || a.kind == "voice";
            if (spots.Count == 0 && !sound) throw new ToolError("Say in spots where it goes.");
            foreach (var spot in spots) Check(spot, deep);
            Undo.IncrementCurrentGroup(); // a step of its own, not part of what the user did meanwhile
            var step = Undo.GetCurrentGroup();
            var made = new List<Transform>();
            foreach (var spot in spots.Count > 0 ? spots : new JArray { null })
            {
                var thing = main == null ? null : InScene.Make(a, main);
                if (thing == null) throw new ToolError(main == null || !new[] { "model", "animation", "sprite", "background", "audio", "voice" }.Contains(a.kind)
                    ? $"Art of the kind {a.kind} doesn't go in a scene by itself. Use it from the game's code." : $"Unity can't read {main}. Its Console says why.");
                InScene.Add(thing, slot.Split('/').Last());
                if (spot.HasValues)
                {
                    if (sound) thing.GetComponent<AudioSource>().spatialBlend = 1; // it comes from that place
                    Place(thing.transform, spot);
                }
                made.Add(thing.transform);
            }
            Undo.SetCurrentGroupName("Game Assets: add " + slot);
            Undo.CollapseUndoOperations(step);
            Selection.objects = made.Select(t => (Object)t.gameObject).ToArray();
            ShowUser(made);
            return Said("Added to the scene, not saved yet:", made);
        }

        static void Check(JToken spot, bool deep)
        {
            var at = spot["at"].Count();
            var turn = spot["turn"].Count();
            if (at == 2 && deep) throw new ToolError("Give at as [x, y, z]: that is a 3D place. Nothing was changed.");
            if (turn == 1 && deep) throw new ToolError("Give turn as [x, y, z] degrees: that is a 3D turn. Nothing was changed.");
        }

        /// <summary>Makes it stand at the spot. What the spot leaves out stays as it is.</summary>
        static void Place(Transform thing, JToken spot)
        {
            Vector3 Three(JToken v, float rest) => new Vector3((float)v[0], (float)v[1], v.Count() > 2 ? (float)v[2] : rest);
            var own = Own(thing);
            var there = spot["at"].HasValues ? Three(spot["at"], thing.position.z) : Stands(thing);
            var turn = spot["turn"];
            if (turn.HasValues) thing.localRotation = (turn.Count() == 1 ? Quaternion.Euler(0, 0, (float)turn[0]) : Quaternion.Euler(Three(turn, 0))) * own.turn;
            if ((float)spot["scale"] > 0) thing.localScale = own.size * (float)spot["scale"];
            thing.position += there - Stands(thing);
        }

        static JObject Change(JObject question)
        {
            var name = (string)question["thing"];
            var all = Things();
            var thing = Named(all, name);
            if (!Added.Has(thing.gameObject)) throw new ToolError($"{name} wasn't added with this tool, so it is the user's to change.");
            Undo.IncrementCurrentGroup();
            if ((bool)question["remove"])
            {
                if (thing.GetComponentsInChildren<Transform>(true).Any(t => t != thing && PrefabUtility.GetNearestPrefabInstanceRoot(t) != (IsModel(thing.gameObject) ? thing.gameObject : null) || PrefabUtility.IsAddedGameObjectOverride(t.gameObject) && t != thing))
                    throw new ToolError($"{name} holds other things of the user, so it stays.");
                if (PrefabUtility.IsPartOfPrefabInstance(thing) && !PrefabUtility.IsOutermostPrefabInstanceRoot(thing.gameObject)) throw new ToolError($"{name} is part of a prefab, so it can only be taken out there.");
                Undo.SetCurrentGroupName("Game Assets: take out " + thing.name);
                Undo.DestroyObjectImmediate(thing.gameObject);
                return Said($"{name} is out of the scene. Its files are still in the game.", Enumerable.Empty<Transform>());
            }
            Check(question, Deep(all));
            Undo.RecordObject(thing, "Game Assets: move " + thing.name);
            Place(thing, question);
            if (PrefabUtility.IsPartOfPrefabInstance(thing)) PrefabUtility.RecordPrefabInstancePropertyModifications(thing); // or it is lost when the scene is opened again
            Undo.FlushUndoRecordObjects();
            ShowUser(new List<Transform> { thing });
            return Said("Changed, not saved yet:", new[] { thing });
        }

        /// <summary>Turns the user's view to these things, unless they are well in it already.</summary>
        static void ShowUser(List<Transform> things)
        {
            var view = SceneView.lastActiveSceneView;
            if (view == null || view.camera == null || things.Count == 0) return;
            var boxes = things.Select(t => Whole(t) ?? new Bounds(t.position, Vector3.one)).ToList();
            var box = boxes[0];
            foreach (var more in boxes) box.Encapsulate(more);
            var corners = from x in new[] { box.min.x, box.max.x } from y in new[] { box.min.y, box.max.y } from z in new[] { box.min.z, box.max.z } select view.camera.WorldToViewportPoint(new Vector3(x, y, z));
            var spot = view.camera.WorldToViewportPoint(box.center);
            if (view.size < Mathf.Max(box.extents.magnitude, 0.1f) * 40 && Mathf.Abs(spot.x - 0.5f) < 0.3f && Mathf.Abs(spot.y - 0.5f) < 0.3f && corners.All(s => s.z > 0 && s.x > 0 && s.x < 1 && s.y > 0 && s.y < 1)) return;
            view.Frame(box, false);
        }

        static JObject Said(string says, IEnumerable<Transform> things) => new JObject { ["says"] = says, ["things"] = Rows(things) };
    }
}
