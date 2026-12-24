using System.Collections.Generic;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace RareWorks.GameAssets
{
    /// <summary>Remembers which objects this package put in a scene, so the agent leaves alone what the user made. It is kept beside the scene, in UserSettings:
    /// a component on the object would end up in the game.</summary>
    [FilePath("UserSettings/GameAssetsAdded.asset", FilePathAttribute.Location.ProjectFolder)]
    class Added : ScriptableSingleton<Added>
    {
        [SerializeField] List<GameObject> now = new List<GameObject>(); // since the scene was opened
        [SerializeField] List<string> saved = new List<string>(); // Unity's own ids, which an object gets when its scene is saved
        [SerializeField] List<string> places = new List<string>(); // while the game runs: the scene is loaded anew before and after

        public static void Note(GameObject thing) => instance.now.Add(thing);

        public static bool Has(GameObject thing) => instance.now.Contains(thing) || instance.saved.Contains(Id(thing));

        static string Id(GameObject thing) => GlobalObjectId.GetGlobalObjectIdSlow(thing).ToString();

        [InitializeOnLoadMethod]
        static void Begin()
        {
            EditorSceneManager.sceneSaved += scene =>
            {
                var ids = instance.now.Where(o => o != null && o.scene == scene).Select(Id).Except(instance.saved).ToList();
                if (ids.Count == 0) return;
                instance.saved.AddRange(ids);
                instance.Save(true);
            };
            EditorApplication.playModeStateChanged += change =>
            {
                if (change == PlayModeStateChange.ExitingEditMode) instance.places = instance.now.Where(o => o != null && o.scene.IsValid()).Select(o => Place(o.transform)).ToList();
                if (change != PlayModeStateChange.EnteredEditMode) return;
                foreach (var place in instance.places)
                    if (At(place) is GameObject thing && !instance.now.Contains(thing)) instance.now.Add(thing);
                instance.places.Clear();
            };
        }

        /// <summary>Where it is in the hierarchy, by number, and its name to be sure.</summary>
        static string Place(Transform thing)
        {
            var numbers = new List<int>();
            for (var t = thing; t != null; t = t.parent) numbers.Insert(0, t.GetSiblingIndex());
            return $"{thing.gameObject.scene.path}|{string.Join("/", numbers)}|{thing.name}";
        }

        static GameObject At(string place)
        {
            for (var i = 0; i < SceneManager.sceneCount; i++)
                foreach (var root in SceneManager.GetSceneAt(i).GetRootGameObjects())
                    if (root.GetComponentsInChildren<Transform>(true).FirstOrDefault(t => Place(t) == place) is Transform found) return found.gameObject;
            return null;
        }
    }
}
