using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace RareWorks.GameAssets
{
    /// <summary>Puts placed art in the open scene, each time as one step the user can undo.</summary>
    static class InScene
    {
        const string Step = "Game Assets: swap";
        static readonly Dictionary<string, string[]> Endings = new Dictionary<string, string[]>
        {
            ["model"] = new[] { ".fbx", ".glb", ".gltf", ".obj" }, ["animation"] = new[] { ".fbx", ".glb", ".gltf" }, ["texture"] = new[] { ".mat", ".png", ".jpg" },
            ["hdri"] = new[] { ".hdr", ".exr" }, ["audio"] = new[] { ".ogg", ".wav", ".mp3" }, ["voice"] = new[] { ".ogg", ".wav", ".mp3" }, ["font"] = new[] { ".ttf", ".otf" },
        };

        /// <summary>The file the game loads: a model, a surface's material, a picture or a sound.</summary>
        public static string Main(string kind, List<string> files)
        {
            var endings = Endings.TryGetValue(kind, out var known) ? known : new[] { ".png", ".jpg" };
            return endings.Select(e => files.FirstOrDefault(f => Path.GetExtension(f).ToLowerInvariant() == e)).FirstOrDefault(f => f != null);
        }

        static IEnumerable<T> All<T>() where T : Component =>
            Enumerable.Range(0, SceneManager.sceneCount).Select(SceneManager.GetSceneAt).Where(s => s.isLoaded).SelectMany(s => s.GetRootGameObjects()).SelectMany(o => o.GetComponentsInChildren<T>(true));

        /// <summary>Everything in the open scenes that shows one of these files. Asked before a swap, while the files are still there.</summary>
        public static List<Object> Users(ICollection<string> files)
        {
            bool Shows(Object art) => art != null && files.Contains(AssetDatabase.GetAssetPath(art));
            var users = new List<Object>();
            users.AddRange(All<SpriteRenderer>().Where(r => Shows(r.sprite)));
            users.AddRange(All<AudioSource>().Where(s => Shows(s.clip)));
            users.AddRange(All<Renderer>().Where(r => r.sharedMaterials.Any(Shows)));
            users.AddRange(All<Transform>().Select(t => t.gameObject).Where(o => PrefabUtility.IsAnyPrefabInstanceRoot(o) && files.Contains(PrefabUtility.GetPrefabAssetPathOfNearestInstanceRoot(o))));
            if (RenderSettings.skybox != null && RenderSettings.skybox.HasProperty("_MainTex") && Shows(RenderSettings.skybox.mainTexture)) users.Add(RenderSettings.skybox);
            return users;
        }

        /// <summary>A swap keeps a file's identity, so the scene follows by itself, unless the new art is another type of file: then its users get it here.</summary>
        public static bool Swap(List<Object> users, string main, string look)
        {
            users = users.Where(u => u != null).ToList();
            if (users.Count == 0) return false;
            var clip = AssetDatabase.LoadAssetAtPath<AudioClip>(main);
            var picture = AssetDatabase.LoadAssetAtPath<Texture>(main);
            var model = AssetDatabase.LoadAssetAtPath<GameObject>(main);
            Undo.SetCurrentGroupName(Step);
            foreach (var user in users)
            {
                if (user is AudioSource source && clip != null && source.clip != clip) Change(source, () => source.clip = clip);
                else if (user is SpriteRenderer shown && shown.sprite == null && AsSprite(main, look) is Sprite sprite) Change(shown, () => shown.sprite = sprite);
                else if (user is Material sky && picture != null && sky.mainTexture != picture) Change(sky, () => sky.mainTexture = picture);
                else if (user is GameObject thing && model != null && PrefabUtility.GetPrefabAssetPathOfNearestInstanceRoot(thing) != main)
                    PrefabUtility.ReplacePrefabAssetOfPrefabInstance(thing, model, new PrefabReplacingSettings // the object stays, with its size, components and children
                    {
                        changeRootNameToAssetName = false, logInfo = false, objectMatchMode = ObjectMatchMode.ByHierarchy, prefabOverridesOptions = PrefabOverridesOptions.KeepAllPossibleOverrides,
                    }, InteractionMode.UserAction);
            }
            return true;
        }

        static void Change(Object thing, System.Action change)
        {
            Undo.RecordObject(thing, Step);
            change();
            if (PrefabUtility.IsPartOfPrefabInstance(thing)) PrefabUtility.RecordPrefabInstancePropertyModifications(thing); // or it is lost when the scene is opened again
            EditorUtility.SetDirty(thing);
        }

        /// <returns>What happened, or "" when this kind does not go in a scene.</returns>
        public static string Put(Found a, string slot, string main, GameObject[] selected)
        {
            if (a.kind == "texture") return Surface(AssetDatabase.LoadAssetAtPath<Material>(main), selected);
            if (a.kind == "hdri") return Sky(slot, main);
            var thing = Make(a, main);
            if (thing == null) return a.kind == "model" || a.kind == "animation" ? "Unity could not read it as a model; the Console says why." : "";
            return Add(thing, slot);
        }

        /// <summary>A new object that shows this art, or null when Unity can't read it or the kind does not go in a scene.</summary>
        public static GameObject Make(Found a, string main)
        {
            switch (a.kind)
            {
                case "model":
                case "animation":
                    var model = AssetDatabase.LoadAssetAtPath<GameObject>(main);
                    return model == null ? null : (GameObject)PrefabUtility.InstantiatePrefab(model);
                case "audio":
                case "voice":
                    var clip = AssetDatabase.LoadAssetAtPath<AudioClip>(main);
                    if (clip == null) return null;
                    var source = new GameObject().AddComponent<AudioSource>();
                    source.clip = clip;
                    source.playOnAwake = false;
                    return source.gameObject;
                case "sprite":
                case "background":
                    var sprite = AsSprite(main, a.look);
                    if (sprite == null) return null;
                    var renderer = new GameObject().AddComponent<SpriteRenderer>();
                    renderer.sprite = sprite;
                    return renderer.gameObject;
                default:
                    return null;
            }
        }

        public static string Add(GameObject thing, string slot)
        {
            StageUtility.PlaceGameObjectInCurrentStage(thing);
            thing.name = slot;
            GameObjectUtility.EnsureUniqueNameForSibling(thing);
            Undo.RegisterCreatedObjectUndo(thing, "Game Assets: add " + slot);
            Added.Note(thing);
            Selection.activeGameObject = thing;
            return $"It is in the scene as {thing.name}." + OddSize(thing);
        }

        /// <summary>Makers work in all kinds of units. A model far too big or small to see is worth a word.</summary>
        static string OddSize(GameObject thing)
        {
            var parts = thing.GetComponentsInChildren<Renderer>().Where(r => !(r is SpriteRenderer)).ToArray();
            if (parts.Length == 0) return "";
            var box = parts[0].bounds;
            foreach (var part in parts) box.Encapsulate(part.bounds);
            var longest = Mathf.Max(box.size.x, box.size.y, box.size.z);
            return longest == 0 || longest > 0.05f && longest < 50 ? "" : $" It is {longest.ToString(longest > 1 ? "0" : "0.###", System.Globalization.CultureInfo.InvariantCulture)} m across there, so you may want to scale it.";
        }

        public static string Surface(Material material, GameObject[] selected)
        {
            if (material == null) return "";
            var renderers = selected.Where(o => o != null).Select(o => o.GetComponent<Renderer>()).Where(r => r is MeshRenderer || r is SkinnedMeshRenderer).ToArray();
            if (renderers.Length == 0) return "Select an object with a mesh first to get a surface on it.";
            Undo.RecordObjects(renderers, "Game Assets: surface");
            foreach (var renderer in renderers)
            {
                renderer.sharedMaterials = Enumerable.Repeat(material, Mathf.Max(1, renderer.sharedMaterials.Length)).ToArray();
                if (PrefabUtility.IsPartOfPrefabInstance(renderer)) PrefabUtility.RecordPrefabInstancePropertyModifications(renderer); // or it is lost when the scene is opened again
            }
            return renderers.Length == 1 ? "It is on the selected object." : $"It is on the {renderers.Length} selected objects.";
        }

        public static string Sky(string slot, string main)
        {
            var picture = AssetDatabase.LoadAssetAtPath<Texture>(main);
            var shader = Shader.Find("Skybox/Panoramic");
            if (picture == null || shader == null) return "";
            var path = Path.ChangeExtension(main, null) + "-skybox.mat";
            var sky = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (sky == null)
            {
                sky = new Material(shader);
                AssetDatabase.CreateAsset(sky, path);
            }
            sky.mainTexture = picture;
            EditorUtility.SetDirty(sky);
            AssetDatabase.SaveAssetIfDirty(sky);
            Undo.SetCurrentGroupName("Game Assets: sky");
            // Setting RenderSettings.skybox can't be undone. A change to the object behind it can, and only this method of Unity gives it.
            var settings = typeof(RenderSettings).GetMethod("GetRenderSettings", BindingFlags.Static | BindingFlags.NonPublic | BindingFlags.Public)?.Invoke(null, null) as Object;
            if (settings == null) RenderSettings.skybox = sky;
            else
                using (var light = new SerializedObject(settings))
                {
                    light.FindProperty("m_SkyboxMaterial").objectReferenceValue = sky;
                    light.ApplyModifiedProperties();
                }
            EditorSceneManager.MarkSceneDirty(SceneManager.GetActiveScene());
            DynamicGI.UpdateEnvironment();
            return "It is the sky of your scene.";
        }

        /// <summary>The picture as a sprite. In a 3D project Unity reads new pictures as plain textures, so that is changed here.</summary>
        static Sprite AsSprite(string path, string look)
        {
            var sprite = AssetDatabase.LoadAssetAtPath<Sprite>(path);
            var pixels = look == "pixel"; // sharp corners and its own colors
            if (!(AssetImporter.GetAtPath(path) is TextureImporter importer) || sprite != null && (!pixels || importer.filterMode == FilterMode.Point)) return sprite;
            if (sprite == null)
            {
                importer.textureType = TextureImporterType.Sprite;
                importer.spriteImportMode = SpriteImportMode.Single;
            }
            if (pixels)
            {
                importer.filterMode = FilterMode.Point;
                importer.textureCompression = TextureImporterCompression.Uncompressed;
            }
            importer.SaveAndReimport();
            return AssetDatabase.LoadAssetAtPath<Sprite>(path);
        }
    }
}
