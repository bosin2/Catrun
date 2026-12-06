#include "Sound/CatrunPortalAudio.h"
#include "Sound/CatrunSfx.h"
#include "Components/AudioComponent.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Kismet/GameplayStatics.h"
#include "LevelSequence.h"
#include "LevelSequenceActor.h"
#include "LevelSequencePlayer.h"

namespace
{
	// Without a sequence player the score runs on time since the trigger; give the director this long to start it.
	constexpr float FindPlayerGrace = 1.5f;
}

void UCatrunPortalAudio::Begin(const UObject* WorldContext, ECatrunPortalScore Which)
{
	UWorld* World = WorldContext ? WorldContext->GetWorld() : nullptr;
	if (!UCatrunSfxLibrary::CanPlay(World)) return;
	if (auto* Self = World->GetSubsystem<UCatrunPortalAudio>()) Self->Start(Which);
}

float UCatrunPortalAudio::EvaluateEnvelope(const TArray<FVector2D>& Envelope, float Time)
{
	if (Envelope.IsEmpty() || Time < Envelope[0].X || Time > Envelope.Last().X) return 0.f;
	for (int32 i = 1; i < Envelope.Num(); ++i)
	{
		const FVector2D& A = Envelope[i - 1];
		const FVector2D& B = Envelope[i];
		if (Time <= B.X)
			return B.X - A.X <= KINDA_SMALL_NUMBER ? B.Y : FMath::Lerp(A.Y, B.Y, (Time - A.X) / (B.X - A.X));
	}
	return Envelope.Last().Y;
}

bool UCatrunPortalAudio::ShouldCreateSubsystem(UObject* Outer) const
{
	const UWorld* World = Cast<UWorld>(Outer);
	return World && World->IsGameWorld() && Super::ShouldCreateSubsystem(Outer);
}

ETickableTickType UCatrunPortalAudio::GetTickableTickType() const
{
	return IsTemplate() ? ETickableTickType::Never : ETickableTickType::Conditional;
}

TStatId UCatrunPortalAudio::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UCatrunPortalAudio, STATGROUP_Tickables);
}

const FCatrunPortalScore* UCatrunPortalAudio::GetScore() const
{
	const UCatrunSfxSettings* S = GetDefault<UCatrunSfxSettings>();
	return Score == ECatrunPortalScore::Departure ? &S->PortalDepartureScore : &S->PortalArrivalScore;
}

ULevelSequencePlayer* UCatrunPortalAudio::FindPlayer() const
{
	const FCatrunPortalScore* S = GetScore();
	for (TActorIterator<ALevelSequenceActor> It(GetWorld()); It; ++It)
	{
		const ULevelSequence* Sequence = It->GetSequence();
		ULevelSequencePlayer* Candidate = It->GetSequencePlayer();
		if (Sequence && Candidate && Sequence->GetFName() == S->SequenceName && Candidate->IsPlaying()) return Candidate;
	}
	return nullptr;
}

void UCatrunPortalAudio::Start(ECatrunPortalScore Which)
{
	Stop();
	Score = Which;
	bActive = true;
	bSawPlaying = false;
	Elapsed = 0.f;
	LastTime = -1.f;
	Player = FindPlayer();
	float Volume = 1.f, Pitch = 1.f;
	if (USoundBase* Sound = UCatrunSfxLibrary::PickSound(ECatrunSfx::PortalHumLoop, Volume, Pitch))
	{
		// 2D: the cinematic cuts between cameras, a positioned source would jump in level on every cut.
		HumBaseVolume = Volume;
		Hum = UGameplayStatics::SpawnSound2D(this, Sound, 0.001f, Pitch, 0.f, nullptr, false, false);
	}
	Tick(0.f);
}

void UCatrunPortalAudio::Stop()
{
	if (UAudioComponent* Audio = Hum.Get())
	{
		Audio->bAutoDestroy = true;
		Audio->FadeOut(.25f, 0.f);
	}
	Hum.Reset();
	Player.Reset();
	bActive = false;
}

void UCatrunPortalAudio::Deinitialize()
{
	Stop();
	Super::Deinitialize();
}

void UCatrunPortalAudio::Tick(float DeltaTime)
{
	if (!bActive) return;
	const FCatrunPortalScore* S = GetScore();
	Elapsed += DeltaTime;
	if (!Player.IsValid() && !bSawPlaying) Player = FindPlayer();

	float Time;
	if (ULevelSequencePlayer* P = Player.Get())
	{
		if (!P->IsPlaying())
		{
			// Finished or aborted (lease released, travel): the picture is gone, so is the sound.
			if (bSawPlaying || Elapsed > FindPlayerGrace) { Stop(); return; }
			Time = 0.f;
		}
		else
		{
			bSawPlaying = true;
			Time = P->GetCurrentTime().AsSeconds();
		}
	}
	else
	{
		if (bSawPlaying || Elapsed > S->Length + FindPlayerGrace) { Stop(); return; }
		// Wait at the start for the director to begin the sequence; if it never shows up, run on our own clock.
		Time = Elapsed <= FindPlayerGrace ? 0.f : Elapsed - FindPlayerGrace;
	}

	if (UAudioComponent* Audio = Hum.Get())
		Audio->SetVolumeMultiplier(FMath::Max(.001f, HumBaseVolume * EvaluateEnvelope(S->HumEnvelope, Time)));

	// Cues crossed since the last tick (a backwards jump, e.g. a restarted sequence, rearms them).
	if (Time < LastTime) LastTime = -1.f;
	for (const FCatrunAnimSoundCue& Cue : S->Cues)
		if (Cue.Time > LastTime && Cue.Time <= Time)
			UCatrunSfxLibrary::PlaySfx2D(this, Cue.Sound, Cue.Volume);
	LastTime = Time;
}
