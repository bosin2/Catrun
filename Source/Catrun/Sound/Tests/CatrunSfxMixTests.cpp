#if WITH_DEV_AUTOMATION_TESTS

#include "Misc/AutomationTest.h"
#include "Sound/CatrunSfx.h"
#include "Sound/CatrunPortalAudio.h"
#include "Sound/SoundClass.h"
#include "Sound/SoundSubmix.h"
#include "Sound/SoundWave.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunSfxMixTest, "Catrun.Sound.SfxSetIsWiredToTheSharedMix",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FCatrunSfxMixTest::RunTest(const FString&)
{
	const UCatrunSfxSettings* S = GetDefault<UCatrunSfxSettings>();
	const UEnum* Enum = StaticEnum<ECatrunSfx>();
	for (int32 I = 0; I < Enum->NumEnums() - 1; ++I) // last entry is _MAX
	{
		const ECatrunSfx Id = static_cast<ECatrunSfx>(Enum->GetValueByIndex(I));
		const FString Name = Enum->GetNameStringByIndex(I);
		const FCatrunSfxEntry* E = S->Entries.Find(Id);
		if (!TestTrue(*FString::Printf(TEXT("%s has a sound"), *Name), E && !E->Sounds.IsEmpty())) continue;
		for (const TSoftObjectPtr<USoundBase>& Soft : E->Sounds)
		{
			const USoundWave* Wave = Cast<USoundWave>(Soft.LoadSynchronous());
			if (!TestNotNull(*FString::Printf(TEXT("%s loads %s"), *Name, *Soft.ToString()), Wave)) continue;
			TestNotNull(*FString::Printf(TEXT("%s has a shared sound class"), *Name), Wave->SoundClassObject.Get());
			TestNotNull(*FString::Printf(TEXT("%s goes through a shared submix"), *Name), Wave->SoundSubmixObject.Get());
			TestEqual(*FString::Printf(TEXT("%s loops only if it is a loop sound"), *Name),
				Wave->bLooping, Soft.ToString().Contains(TEXT("_Loop")));
			// Room reverb is optional: the sounds the user asked to be dry (2026-12-07) have no send.
			for (const FSoundSubmixSendInfo& Send : Wave->SoundSubmixSends)
				TestNotNull(*FString::Printf(TEXT("%s sends to a real submix"), *Name), Send.SoundSubmix.Get());
		}
	}
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunPortalScoreTest, "Catrun.Sound.PortalScoresFollowTheirCinematics",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FCatrunPortalScoreTest::RunTest(const FString&)
{
	const TArray<FVector2D> Env = {{1.f, 0.f}, {3.f, 1.f}, {4.f, 0.f}};
	TestEqual(TEXT("silent before the envelope"), UCatrunPortalAudio::EvaluateEnvelope(Env, .5f), 0.f);
	TestEqual(TEXT("linear between points"), UCatrunPortalAudio::EvaluateEnvelope(Env, 2.f), .5f);
	TestEqual(TEXT("silent after the envelope"), UCatrunPortalAudio::EvaluateEnvelope(Env, 5.f), 0.f);

	const UCatrunSfxSettings* S = GetDefault<UCatrunSfxSettings>();
	for (const FCatrunPortalScore* Score : {&S->PortalDepartureScore, &S->PortalArrivalScore})
	{
		TestFalse(TEXT("score names its sequence"), Score->SequenceName.IsNone());
		for (int32 i = 1; i < Score->HumEnvelope.Num(); ++i)
			TestTrue(TEXT("envelope times ascend"), Score->HumEnvelope[i].X >= Score->HumEnvelope[i - 1].X);
		for (const FCatrunAnimSoundCue& Cue : Score->Cues)
		{
			TestTrue(TEXT("cue inside the cinematic"), Cue.Time >= 0.f && Cue.Time < Score->Length);
			TestTrue(TEXT("cue sound has an entry"), S->Entries.Contains(Cue.Sound));
		}
	}
	TestTrue(TEXT("hum loop entry"), S->Entries.Contains(ECatrunSfx::PortalHumLoop));
	return true;
}

#endif
