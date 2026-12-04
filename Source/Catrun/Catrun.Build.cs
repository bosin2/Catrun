using UnrealBuildTool;

public class Catrun : ModuleRules
{
	public Catrun(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		// Lets sources include headers relative to the module root, e.g. "Sound/SoundTypes.h".
		PublicIncludePaths.Add(ModuleDirectory);

		PublicDependencyModuleNames.AddRange(new string[]
		{
			"Core",
			"CoreUObject",
			"Engine",
			"DeveloperSettings",
			"InputCore",
			"EnhancedInput",
			"AIModule",
			"NavigationSystem",
			"GameplayTasks",
			"UMG",
			"Slate",
			"SlateCore"
		});
		PrivateDependencyModuleNames.AddRange(new[] { "ImageCore", "Json", "PhysicsCore", "Chaos", "ChaosCore", "MediaAssets", "LevelSequence", "MovieScene", "MovieSceneTracks", "AnimGraphRuntime" });
		if (Target.bBuildEditor)
		{
			// Opt-in Slate material QA flushes rendering and inspects the active shader platform.
			PrivateDependencyModuleNames.AddRange(new[] { "RenderCore", "RHI" });
		}
	}
}
