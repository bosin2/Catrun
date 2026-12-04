// UCatrunWatercolorTransitionWidget flow tests (2026-12-02, Claude).
// Logic tests run everywhere (no RHI needed): they use a transient User Interface UMaterial and step time with
// AdvanceForTests, the same Step() the core ticker runs. The Slate widget-path test is opt-in like the material QA:
//   -CatrunWipeQA=/Game/UI/Transitions/CodexClaude_20261202/Run_<id>/M_UI_WatercolorWipe   (real RHI, -d3d12)
// It renders the actual widget (TakeWidget) with FWidgetRenderer at the start, middle and end of a reveal (editor builds only).

#include "Misc/AutomationTest.h"

#include <limits>
#include "Components/Image.h"
#include "Materials/Material.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "UI/CatrunWatercolorTransitionWidget.h"
#if WITH_EDITOR
// Slate pixel path only (RenderCore/RHI are editor-only private deps of this module, see Catrun.Build.cs).
#include "AssetCompilingManager.h"
#include "Engine/Texture2D.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Framework/Application/SlateApplication.h"
#include "MaterialShared.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/ScopeExit.h"
#include "RHIShaderPlatform.h"
#include "RenderingThread.h"
#include "ShaderCompiler.h"
#include "Slate/WidgetRenderer.h"
#include "TextureResource.h"
#endif

#if WITH_DEV_AUTOMATION_TESTS

namespace CatrunTransitionTest
{
	struct FFixture
	{
		UCatrunWatercolorTransitionWidget* Widget = nullptr;
		UMaterial* UiMaterial = nullptr;
		UMaterial* SurfaceMaterial = nullptr;
		TArray<bool> Finished;   // bReveal of each completion, in order

		FFixture()
		{
			UiMaterial = NewObject<UMaterial>(GetTransientPackage());
			UiMaterial->MaterialDomain = MD_UI;
			SurfaceMaterial = NewObject<UMaterial>(GetTransientPackage());
			Widget = NewObject<UCatrunWatercolorTransitionWidget>(GetTransientPackage());
			for (UObject* O : {static_cast<UObject*>(UiMaterial), static_cast<UObject*>(SurfaceMaterial), static_cast<UObject*>(Widget)}) O->AddToRoot();
			Widget->Initialize();
			Widget->OnTransitionFinishedNative.AddLambda([this](bool bReveal) { Finished.Add(bReveal); });
		}
		~FFixture()
		{
			if (IsValid(Widget)) Widget->Cancel();
			for (UObject* O : {static_cast<UObject*>(UiMaterial), static_cast<UObject*>(SurfaceMaterial), static_cast<UObject*>(Widget)})
				if (IsValid(O)) O->RemoveFromRoot();
		}
		float MidProgress() const
		{
			float V = -1.f;
			if (UMaterialInstanceDynamic* Mid = Widget->GetMaterialInstanceForTests()) Mid->GetScalarParameterValue(FName(TEXT("Progress")), V);
			return V;
		}
	};
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunTransitionRefusalTest, "Catrun.UI.WatercolorTransition.RefusesWithoutUserInterfaceMaterial",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunTransitionRefusalTest::RunTest(const FString&)
{
	// Intentional refusals log a Warning each; declare them exactly so they do not pollute the suite.
	AddExpectedMessagePlain(TEXT("WipeMaterial is not set"), ELogVerbosity::Warning, EAutomationExpectedMessageFlags::Contains, 3);
	AddExpectedMessagePlain(TEXT("SetWipeMaterial requires a User Interface domain material"), ELogVerbosity::Warning, EAutomationExpectedMessageFlags::Contains, 2);
	AddExpectedMessagePlain(TEXT("SetWipeMaterial refused while a transition is playing"), ELogVerbosity::Warning, EAutomationExpectedMessageFlags::Contains, 1);
	CatrunTransitionTest::FFixture F;
	TestFalse(TEXT("No material set: PlayReveal refuses"), F.Widget->PlayReveal(nullptr, 1.f));
	TestFalse(TEXT("No material set: PlayCover refuses"), F.Widget->PlayCover(nullptr, 1.f));
	TestFalse(TEXT("Refusal leaves the widget idle"), F.Widget->IsPlaying());
	TestFalse(TEXT("Refusal registers no ticker"), F.Widget->HasActiveTickerForTests());
	TestFalse(TEXT("Refusal reports a reason"), F.Widget->GetLastError().IsEmpty());
	TestFalse(TEXT("Surface material is refused"), F.Widget->SetWipeMaterial(F.SurfaceMaterial));
	TestFalse(TEXT("Null material is refused"), F.Widget->SetWipeMaterial(nullptr));
	TestFalse(TEXT("Still refuses to play after rejected assignments"), F.Widget->PlayReveal(nullptr, 1.f));
	TestTrue(TEXT("User Interface material is accepted"), F.Widget->SetWipeMaterial(F.UiMaterial));
	TestTrue(TEXT("Then it plays (fixture has no player context: NativeOnInitialized never ran)"), F.Widget->PlayReveal(nullptr, 1.f));
	TestTrue(TEXT("Standalone widget created its own full-size image on demand, brushed with the material instance"),
		F.Widget->GetImageForTests() && F.Widget->GetMaterialInstanceForTests()
		&& F.Widget->GetImageForTests()->GetBrush().GetResourceObject() == F.Widget->GetMaterialInstanceForTests());
	TestFalse(TEXT("Material cannot change mid-transition"), F.Widget->SetWipeMaterial(F.UiMaterial));
	TestEqual(TEXT("No completion from refusals"), F.Finished.Num(), 0);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunTransitionPrepareTest, "Catrun.UI.WatercolorTransition.PreparePictureKeepsFullRevealAndReusesBrush",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunTransitionPrepareTest::RunTest(const FString&)
{
	CatrunTransitionTest::FFixture F;
	if (!TestTrue(TEXT("Material accepted"), F.Widget->SetWipeMaterial(F.UiMaterial))) return false;
	if (!TestTrue(TEXT("Picture prepared before playback"), F.Widget->PreparePicture(nullptr))) return false;
	auto* PreparedMid = F.Widget->GetMaterialInstanceForTests();
	auto* PreparedImage = F.Widget->GetImageForTests();
	TestTrue(TEXT("Prepared brush already references its persistent MID"), PreparedImage && PreparedMid
		&& PreparedImage->GetBrush().GetResourceObject() == PreparedMid);
	TestFalse(TEXT("Preparation does not start a ticker or transition"), F.Widget->IsPlaying() || F.Widget->HasActiveTickerForTests());
	TestEqual(TEXT("Preparation emits no completion"), F.Finished.Num(), 0);
	F.Widget->AdvanceForTests(10.f);
	TestEqual(TEXT("Prepared picture remains fully covered while waiting"), F.Widget->GetProgress(), 0.f);
	if (!TestTrue(TEXT("Reveal starts normally"), F.Widget->PlayReveal(nullptr, 2.f))) return false;
	TestTrue(TEXT("Reveal reuses prepared MID and brush"), PreparedMid == F.Widget->GetMaterialInstanceForTests()
		&& PreparedImage == F.Widget->GetImageForTests() && PreparedImage->GetBrush().GetResourceObject() == PreparedMid);
	AddExpectedMessagePlain(TEXT("PreparePicture requires an idle, live widget"), ELogVerbosity::Warning, EAutomationExpectedMessageFlags::Contains, 1);
	TestFalse(TEXT("Preparation cannot reset a running transition"), F.Widget->PreparePicture(nullptr));
	F.Widget->AdvanceForTests(1.f);
	TestEqual(TEXT("Half the real duration remains half progress"), F.Widget->GetProgress(), .5f);
	TestEqual(TEXT("No early completion after prewarm"), F.Finished.Num(), 0);
	F.Widget->AdvanceForTests(1.f);
	TestEqual(TEXT("Exactly one completion at full duration"), F.Finished.Num(), 1);
	TestEqual(TEXT("Reveal still ends clear"), F.Widget->GetProgress(), 1.f);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunTransitionPaintHandoffTest, "Catrun.UI.WatercolorTransition.PreparedPaintRequiresLaterFrameAndResets",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunTransitionPaintHandoffTest::RunTest(const FString&)
{
	CatrunTransitionTest::FFixture F;
	F.Widget->SetWipeMaterial(F.UiMaterial);
	F.Widget->PreparePicture(nullptr);
	TestFalse(TEXT("Resource preparation alone is not presentation"), F.Widget->PreparedPaintReadyForTests(100));
	F.Widget->AdvanceForTests(10.f);
	TestFalse(TEXT("Elapsed time alone cannot acknowledge paint"), F.Widget->PreparedPaintReadyForTests(100));
	// Simulates the acknowledgment issued after NativePaint's child paint. Actual
	// display coverage is checked by the separate whole-viewport runtime capture.
	F.Widget->RecordPreparedPaintForTests(100);
	TestFalse(TEXT("The paint frame itself cannot release the backing image"), F.Widget->PreparedPaintReadyForTests(100));
	TestTrue(TEXT("A later frame can hand off from the backing image"), F.Widget->PreparedPaintReadyForTests(101));
	F.Widget->PreparePicture(nullptr);
	TestFalse(TEXT("New preparation rejects stale paint acknowledgment"), F.Widget->PreparedPaintReadyForTests(102));
	F.Widget->Cancel();
	F.Widget->RecordPreparedPaintForTests(103);
	TestFalse(TEXT("Cancelled preparation cannot be rearmed by late paint"), F.Widget->PreparedPaintReadyForTests(104));
	TestEqual(TEXT("Waiting/cancel never emits completion"), F.Finished.Num(), 0);
	TestFalse(TEXT("Waiting/cancel never leaves a ticker"), F.Widget->HasActiveTickerForTests());
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunTransitionEndpointsTest, "Catrun.UI.WatercolorTransition.RevealCoverEndExactlyAndOnce",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunTransitionEndpointsTest::RunTest(const FString&)
{
	CatrunTransitionTest::FFixture F;
	if (!TestTrue(TEXT("Material accepted"), F.Widget->SetWipeMaterial(F.UiMaterial))) return false;
	if (!TestTrue(TEXT("Reveal starts"), F.Widget->PlayReveal(nullptr, 2.f, 3.f))) return false;
	TestTrue(TEXT("Playing with an active ticker"), F.Widget->IsPlaying() && F.Widget->HasActiveTickerForTests());
	TestEqual(TEXT("Reveal starts fully covered"), F.Widget->GetProgress(), 0.f);
	TestEqual(TEXT("Material receives the start value"), F.MidProgress(), 0.f);
	float Prev = 0.f;
	for (int32 I = 0; I < 3; ++I)
	{
		F.Widget->AdvanceForTests(.5f);
		const float P = F.Widget->GetProgress();
		TestTrue(*FString::Printf(TEXT("Reveal increases strictly inside (0,1) at step %d (%f)"), I, P), P > Prev && P < 1.f);
		Prev = P;
	}
	TestEqual(TEXT("No completion before the end"), F.Finished.Num(), 0);
	F.Widget->AdvanceForTests(.75f);   // overshoot
	TestEqual(TEXT("Reveal ends exactly revealed"), F.Widget->GetProgress(), 1.f);
	TestEqual(TEXT("Material receives exactly 1"), F.MidProgress(), 1.f);
	TestEqual(TEXT("Completed exactly once"), F.Finished.Num(), 1);
	TestTrue(TEXT("Completion reports a reveal"), F.Finished.Num() == 1 && F.Finished[0]);
	TestFalse(TEXT("Idle after completion"), F.Widget->IsPlaying());
	TestFalse(TEXT("Ticker removed after completion (idle runs no timing code)"), F.Widget->HasActiveTickerForTests());
	F.Widget->AdvanceForTests(10.f);
	TestEqual(TEXT("Extra steps never complete again"), F.Finished.Num(), 1);

	if (!TestTrue(TEXT("Cover starts"), F.Widget->PlayCover(nullptr, 1.f))) return false;
	TestEqual(TEXT("Cover starts fully revealed"), F.Widget->GetProgress(), 1.f);
	Prev = 1.f;
	for (int32 I = 0; I < 3; ++I)
	{
		F.Widget->AdvanceForTests(.25f);
		const float P = F.Widget->GetProgress();
		TestTrue(*FString::Printf(TEXT("Cover decreases strictly inside (0,1) at step %d (%f)"), I, P), P < Prev && P > 0.f);
		Prev = P;
	}
	F.Widget->AdvanceForTests(.25f);   // exactly the duration
	TestEqual(TEXT("Cover ends exactly covered"), F.Widget->GetProgress(), 0.f);
	TestEqual(TEXT("Second transition completed once"), F.Finished.Num(), 2);
	TestTrue(TEXT("Completion reports a cover"), F.Finished.Num() == 2 && !F.Finished[1]);
	TestFalse(TEXT("Ticker removed again"), F.Widget->HasActiveTickerForTests());
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunTransitionDegenerateTest, "Catrun.UI.WatercolorTransition.NonFiniteDurationAndDelta",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunTransitionDegenerateTest::RunTest(const FString&)
{
	CatrunTransitionTest::FFixture F;
	if (!TestTrue(TEXT("Material accepted"), F.Widget->SetWipeMaterial(F.UiMaterial))) return false;
	const float NaN = std::numeric_limits<float>::quiet_NaN(), Inf = std::numeric_limits<float>::infinity();
	int32 Expected = 0;
	for (float Duration : {0.f, -1.f, NaN, Inf, -Inf})
	{
		const bool bReveal = (Expected % 2) == 0;
		const bool bStarted = bReveal ? F.Widget->PlayReveal(nullptr, Duration) : F.Widget->PlayCover(nullptr, Duration);
		++Expected;
		TestTrue(*FString::Printf(TEXT("Duration %f accepted"), Duration), bStarted);
		TestEqual(*FString::Printf(TEXT("Duration %f completes immediately, once"), Duration), F.Finished.Num(), Expected);
		TestEqual(*FString::Printf(TEXT("Duration %f lands exactly on its endpoint"), Duration), F.Widget->GetProgress(), bReveal ? 1.f : 0.f);
		TestFalse(*FString::Printf(TEXT("Duration %f leaves no ticker"), Duration), F.Widget->HasActiveTickerForTests());
	}
	if (!TestTrue(TEXT("Finite reveal starts"), F.Widget->PlayReveal(nullptr, 1.f))) return false;
	F.Widget->AdvanceForTests(.25f);
	const float Before = F.Widget->GetProgress();
	for (float Delta : {NaN, Inf, -Inf, -1.f, 0.f}) F.Widget->AdvanceForTests(Delta);
	TestEqual(TEXT("Non-finite, negative and zero deltas do not move progress"), F.Widget->GetProgress(), Before);
	TestTrue(TEXT("Progress stays finite"), FMath::IsFinite(F.Widget->GetProgress()));
	TestEqual(TEXT("No completion from ignored deltas"), F.Finished.Num(), Expected);
	TestTrue(TEXT("Non-finite seed is accepted (treated as 0)"), F.Widget->PlayCover(nullptr, 1.f, NaN));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunTransitionCancelReplaceTest, "Catrun.UI.WatercolorTransition.CancelReplaceAndReentrantCompletion",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunTransitionCancelReplaceTest::RunTest(const FString&)
{
	{
		CatrunTransitionTest::FFixture F;
		F.Widget->SetWipeMaterial(F.UiMaterial);
		F.Widget->PlayReveal(nullptr, 1.f);
		F.Widget->AdvanceForTests(.4f);
		const float Frozen = F.Widget->GetProgress();
		F.Widget->Cancel();
		TestFalse(TEXT("Cancel stops"), F.Widget->IsPlaying());
		TestFalse(TEXT("Cancel removes the ticker"), F.Widget->HasActiveTickerForTests());
		F.Widget->AdvanceForTests(5.f);
		TestEqual(TEXT("Cancelled transition never completes"), F.Finished.Num(), 0);
		TestEqual(TEXT("Cancel freezes progress"), F.Widget->GetProgress(), Frozen);

		F.Widget->PlayReveal(nullptr, 1.f);
		F.Widget->AdvanceForTests(.9f);
		F.Widget->PlayCover(nullptr, 1.f);   // replace before the reveal finishes
		TestEqual(TEXT("Replaced transition starts from its own endpoint"), F.Widget->GetProgress(), 1.f);
		F.Widget->AdvanceForTests(1.f);
		TestEqual(TEXT("Only the replacing transition completes"), F.Finished.Num(), 1);
		TestTrue(TEXT("The completion is the cover, not the replaced reveal"), F.Finished.Num() == 1 && !F.Finished[0]);
	}
	{
		// A completion callback starts the next transition: the finishing one never touches it.
		CatrunTransitionTest::FFixture F;
		F.Widget->SetWipeMaterial(F.UiMaterial);
		bool bChained = false;
		F.Widget->OnTransitionFinishedNative.AddLambda([&](bool)
		{
			if (!bChained) { bChained = true; F.Widget->PlayCover(nullptr, 1.f); }
		});
		F.Widget->PlayReveal(nullptr, 1.f);
		F.Widget->AdvanceForTests(1.f);
		TestEqual(TEXT("First completion delivered once"), F.Finished.Num(), 1);
		TestTrue(TEXT("Chained transition is playing after the callback"), F.Widget->IsPlaying() && F.Widget->HasActiveTickerForTests());
		TestEqual(TEXT("Chained transition starts at its own endpoint"), F.Widget->GetProgress(), 1.f);
		F.Widget->AdvanceForTests(1.f);
		TestEqual(TEXT("Chained transition completes once"), F.Finished.Num(), 2);
		TestTrue(TEXT("Order: reveal then cover"), F.Finished.Num() == 2 && F.Finished[0] && !F.Finished[1]);
		F.Widget->AdvanceForTests(1.f);
		TestEqual(TEXT("No duplicate completions"), F.Finished.Num(), 2);
	}
	{
		// A callback starting an immediate transition, and a callback cancelling.
		CatrunTransitionTest::FFixture F;
		F.Widget->SetWipeMaterial(F.UiMaterial);
		int32 Calls = 0;
		F.Widget->OnTransitionFinishedNative.AddLambda([&](bool)
		{
			if (++Calls == 1) F.Widget->PlayCover(nullptr, 0.f);   // nested immediate completion
			else if (Calls == 2) F.Widget->Cancel();
		});
		F.Widget->PlayReveal(nullptr, .5f);
		F.Widget->AdvanceForTests(.5f);
		TestEqual(TEXT("Outer and nested immediate completions each delivered once"), F.Finished.Num(), 2);
		TestEqual(TEXT("Nested cover left the widget covered"), F.Widget->GetProgress(), 0.f);
		TestFalse(TEXT("Nothing left playing or ticking"), F.Widget->IsPlaying() || F.Widget->HasActiveTickerForTests());
	}
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunTransitionRemoveTest, "Catrun.UI.WatercolorTransition.RemoveFromParentCancelsFirst",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunTransitionRemoveTest::RunTest(const FString&)
{
	CatrunTransitionTest::FFixture F;
	F.Widget->SetWipeMaterial(F.UiMaterial);
	F.Widget->PlayReveal(nullptr, 1.f);
	F.Widget->AdvanceForTests(.3f);
	F.Widget->RemoveFromParent();
	TestFalse(TEXT("RemoveFromParent stops the transition"), F.Widget->IsPlaying());
	TestFalse(TEXT("RemoveFromParent removes the ticker"), F.Widget->HasActiveTickerForTests());
	F.Widget->AdvanceForTests(5.f);
	TestEqual(TEXT("Removed transition never completes"), F.Finished.Num(), 0);
	TestTrue(TEXT("Removal is not teardown: the widget can play again"), F.Widget->PlayReveal(nullptr, 0.f));
	TestEqual(TEXT("Replay completes once"), F.Finished.Num(), 1);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunTransitionDestroyTest, "Catrun.UI.WatercolorTransition.DestroyWhilePlayingIsSilent",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunTransitionDestroyTest::RunTest(const FString&)
{
	CatrunTransitionTest::FFixture F;
	F.Widget->SetWipeMaterial(F.UiMaterial);
	F.Widget->PlayReveal(nullptr, 1.f);
	F.Widget->AdvanceForTests(.3f);
	UCatrunWatercolorTransitionWidget* Dying = F.Widget;
	Dying->RemoveFromRoot();
	F.Widget = nullptr;
	Dying->ConditionalBeginDestroy();
	TestFalse(TEXT("BeginDestroy removes the ticker"), Dying->HasActiveTickerForTests());
	TestFalse(TEXT("BeginDestroy stops the transition"), Dying->IsPlaying());
	TestEqual(TEXT("Destruction never broadcasts completion"), F.Finished.Num(), 0);
	return true;
}

// Real engine core ticker (no manual FTSTicker::Tick, no AdvanceForTests): latent commands wait for actual frames.
//  1. A chain of three very short reveals started from completion callbacks finishes on three DIFFERENT frames, each
//     after its start frame (FTSTicker runs callback-added tickers in the same Tick; the start-frame guard must stop the
//     previous delta from being reused), exactly once each, and leaves no ticker.
//  2. Cancel one frame into a transition: no completion afterwards, ticker handle gone.
//  3. RemoveFromParent during a transition: no completion afterwards, ticker handle gone.
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunTransitionRealTickerTest, "Catrun.UI.WatercolorTransition.RealTickerChainCancelRemove",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunTransitionRealTickerTest::RunTest(const FString&)
{
	struct FState
	{
		CatrunTransitionTest::FFixture F;
		TArray<uint64> CompletionFrames;
		TArray<uint64> StartFrames;
		bool bChain = true;
		uint64 Mark = 0;
		double Deadline = 0.0;
		int32 Baseline = 0;
	};
	const TSharedRef<FState> S = MakeShared<FState>();
	if (!TestTrue(TEXT("Material accepted"), S->F.Widget->SetWipeMaterial(S->F.UiMaterial))) return false;
	constexpr float Tiny = .001f;   // shorter than any real frame delta
	// Weak capture: the rooted widget's delegate must not keep the state (and thus itself) alive after the test.
	S->F.Widget->OnTransitionFinishedNative.AddLambda([WeakState = TWeakPtr<FState>(S)](bool)
	{
		const TSharedPtr<FState> Pinned = WeakState.Pin();
		if (!Pinned) return;
		Pinned->CompletionFrames.Add(GFrameCounter);
		if (Pinned->bChain && Pinned->CompletionFrames.Num() < 3)
		{
			Pinned->StartFrames.Add(GFrameCounter);
			Pinned->F.Widget->PlayReveal(nullptr, Tiny);
		}
	});
	S->StartFrames.Add(GFrameCounter);
	if (!TestTrue(TEXT("Chain starts"), S->F.Widget->PlayReveal(nullptr, Tiny))) return false;
	S->Deadline = FPlatformTime::Seconds() + 10.0;

	ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand([this, S]()
	{
		if (S->CompletionFrames.Num() < 3 && FPlatformTime::Seconds() < S->Deadline) return false;
		TestEqual(TEXT("Three chained transitions complete"), S->CompletionFrames.Num(), 3);
		for (int32 I = 0; I < S->CompletionFrames.Num() && I < S->StartFrames.Num(); ++I)
			TestTrue(*FString::Printf(TEXT("Transition %d finished after its start frame (%llu > %llu)"), I, S->CompletionFrames[I], S->StartFrames[I]),
				S->CompletionFrames[I] > S->StartFrames[I]);
		for (int32 I = 1; I < S->CompletionFrames.Num(); ++I)
			TestTrue(*FString::Printf(TEXT("Completion %d on a later frame than %d"), I, I - 1), S->CompletionFrames[I] > S->CompletionFrames[I - 1]);
		S->bChain = false;
		S->Mark = GFrameCounter;
		return true;
	}));
	ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand([this, S]()
	{
		if (GFrameCounter < S->Mark + 3) return false;
		TestEqual(TEXT("No completion after the chain ended"), S->CompletionFrames.Num(), 3);
		TestFalse(TEXT("Idle after the chain: not playing, ticker handle removed"), S->F.Widget->IsPlaying() || S->F.Widget->HasActiveTickerForTests());
		// Cancel scenario
		S->Baseline = S->CompletionFrames.Num();
		TestTrue(TEXT("Cancel scenario starts"), S->F.Widget->PlayReveal(nullptr, .2f));
		S->Mark = GFrameCounter;
		return true;
	}));
	ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand([this, S]()
	{
		if (GFrameCounter < S->Mark + 1) return false;
		S->F.Widget->Cancel();
		TestFalse(TEXT("Cancel removes the real ticker handle"), S->F.Widget->HasActiveTickerForTests());
		S->Deadline = FPlatformTime::Seconds() + .5;
		return true;
	}));
	ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand([this, S]()
	{
		if (FPlatformTime::Seconds() < S->Deadline) return false;
		TestEqual(TEXT("Cancelled transition never completes on the real ticker"), S->CompletionFrames.Num(), S->Baseline);
		// Remove scenario
		TestTrue(TEXT("Remove scenario starts"), S->F.Widget->PlayReveal(nullptr, .2f));
		S->F.Widget->RemoveFromParent();
		TestFalse(TEXT("RemoveFromParent removes the real ticker handle"), S->F.Widget->HasActiveTickerForTests());
		S->Deadline = FPlatformTime::Seconds() + .5;
		return true;
	}));
	ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand([this, S]()
	{
		if (FPlatformTime::Seconds() < S->Deadline) return false;
		TestEqual(TEXT("Removed transition never completes on the real ticker"), S->CompletionFrames.Num(), S->Baseline);
		TestFalse(TEXT("Idle at the end"), S->F.Widget->IsPlaying() || S->F.Widget->HasActiveTickerForTests());
		return true;   // S (and its rooted fixture) is released with the last command
	}));
	return true;
}

#if WITH_EDITOR
namespace CatrunTransitionTest
{
	void FinishShaders()
	{
		FlushAsyncLoading();
		if (!FPlatformProperties::RequiresCookedData())
		{
			UMaterialInterface::SubmitRemainingJobsForWorld(nullptr);
			FAssetCompilingManager::Get().FinishAllCompilation();
			if (GShaderCompilingManager) GShaderCompilingManager->FinishAllCompilation();
		}
		UTexture::ForceUpdateTextureStreaming();
		FlushRenderingCommands();
	}

	bool ShaderReady(UMaterialInterface* Material)
	{
		const UMaterial* Base = Material ? Material->GetMaterial() : nullptr;
		const FMaterialResource* Res = Base ? Base->GetMaterialResource(GMaxRHIShaderPlatform) : nullptr;
		return Res && Res->IsCompilationFinished() && Res->GetGameThreadShaderMap() && Res->IsGameThreadShaderMapComplete()
			&& Res->GetCompileErrors().Num() == 0;
	}

	bool Read(FWidgetRenderer& Renderer, UTextureRenderTarget2D* Target, const TSharedRef<SWidget>& Widget, TArray<FLinearColor>& Px)
	{
		Px.Reset();
		Renderer.DrawWidget(Target, Widget, FVector2D(Target->SizeX, Target->SizeY), 0.f);
		FlushRenderingCommands();
		FTextureRenderTargetResource* Resource = Target->GameThread_GetRenderTargetResource();
		return Resource && Resource->ReadLinearColorPixels(Px) && Px.Num() == Target->SizeX * Target->SizeY;
	}
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunTransitionSlateTest, "Catrun.QA.WatercolorTransition.WidgetSlatePath",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunTransitionSlateTest::RunTest(const FString&)
{
	using namespace CatrunTransitionTest;
	FString MaterialPath;
	if (!FParse::Value(FCommandLine::Get(), TEXT("CatrunWipeQA="), MaterialPath))
	{
		AddInfo(TEXT("Skipped: watercolor transition widget Slate QA requires -CatrunWipeQA=<UI material path> and a real RHI."));
		return true;
	}
	if (!TestTrue(TEXT("Slate initialized with a real RHI"), FSlateApplication::IsInitialized() && FApp::CanEverRender())) return false;
	constexpr int32 W = 64, H = 36;
	UMaterialInterface* Material = LoadObject<UMaterialInterface>(nullptr, *MaterialPath);
	if (!TestNotNull(TEXT("UI material loads"), Material)) return false;
	TArray<UObject*> Rooted;
	auto Keep = [&Rooted](UObject* O) { if (O) { O->AddToRoot(); Rooted.Add(O); } return O; };
	ON_SCOPE_EXIT { for (UObject* O : Rooted) if (IsValid(O)) O->RemoveFromRoot(); };
	Keep(Material);
	FString WidgetClassPath;
	const bool bUseAuthoredBlueprint = FParse::Value(FCommandLine::Get(), TEXT("CatrunWipeWidget="), WidgetClassPath);
	UClass* WidgetClass = UCatrunWatercolorTransitionWidget::StaticClass();
	if (bUseAuthoredBlueprint)
	{
		WidgetClass = LoadClass<UCatrunWatercolorTransitionWidget>(nullptr, *WidgetClassPath);
		if (!TestTrue(TEXT("Requested authored widget Blueprint class loads"), WidgetClass && WidgetClass->ClassGeneratedBy)) return false;
		Keep(WidgetClass);
	}
	auto* Widget = Cast<UCatrunWatercolorTransitionWidget>(Keep(NewObject<UCatrunWatercolorTransitionWidget>(GetTransientPackage(), WidgetClass)));
	if (!TestNotNull(TEXT("Actual transition widget instance"), Widget)) return false;
	ON_SCOPE_EXIT { if (IsValid(Widget)) Widget->Cancel(); };
	Widget->Initialize();
	if (bUseAuthoredBlueprint)
	{
		if (!TestTrue(TEXT("Fresh Blueprint retains the configured UI material without runtime reassignment"),
			Widget->GetConfiguredMaterialForTests() == Material)) return false;
	}
	else if (!TestTrue(TEXT("Material accepted"), Widget->SetWipeMaterial(Material))) return false;

	// Asymmetric quadrant picture: TL red, TR green, BL blue, BR yellow alpha .5 (nearest, linear).
	UTexture2D* Quad = Cast<UTexture2D>(Keep(UTexture2D::CreateTransient(4, 4, PF_B8G8R8A8)));
	if (!TestNotNull(TEXT("Quadrant texture"), Quad)) return false;
	{
		const FColor TL(255, 0, 0, 255), TR(0, 255, 0, 255), BL(0, 0, 255, 255), BR(255, 255, 0, 128);
		FColor* Data = static_cast<FColor*>(Quad->GetPlatformData()->Mips[0].BulkData.Lock(LOCK_READ_WRITE));
		for (int32 Y = 0; Y < 4; ++Y)
			for (int32 X = 0; X < 4; ++X) Data[Y * 4 + X] = Y < 2 ? (X < 2 ? TL : TR) : (X < 2 ? BL : BR);
		Quad->GetPlatformData()->Mips[0].BulkData.Unlock();
		Quad->SRGB = false;
		Quad->Filter = TF_Nearest;
		Quad->UpdateResource();
	}
	if (!TestTrue(TEXT("Reveal starts"), Widget->PlayReveal(Quad, 1.f))) return false;
	auto* Target = Cast<UTextureRenderTarget2D>(Keep(NewObject<UTextureRenderTarget2D>(GetTransientPackage())));
	Target->ClearColor = FLinearColor::Transparent;
	Target->InitCustomFormat(W, H, PF_FloatRGBA, true);
	Target->UpdateResourceImmediate(true);
	// Held only here (no other TSharedRef copies) so dropping it later really destroys the SObjectWidget.
	TSharedPtr<SWidget> SlateHolder = Widget->TakeWidget();
	FWidgetRenderer Renderer(false, true);
	FinishShaders();   // after widget, brush, MID and picture exist; before the first draw
	if (!TestTrue(TEXT("UI material shader map complete before the first widget draw"), ShaderReady(Material))) return false;

	TArray<FLinearColor> Px;
	if (!TestTrue(TEXT("Start frame readback complete"), Read(Renderer, Target, SlateHolder.ToSharedRef(), Px))) return false;
	const FLinearColor Want[4] = {FLinearColor(1, 0, 0), FLinearColor(0, 1, 0), FLinearColor(0, 0, 1), FLinearColor(128.f / 255.f, 128.f / 255.f, 0)};
	int32 Wrong = 0, Checked = 0;
	for (int32 Y = 0; Y < H; ++Y)
		for (int32 X = 0; X < W; ++X)
		{
			if (X == W / 2 - 1 || X == W / 2 || Y == H / 2 - 1 || Y == H / 2) continue;
			const FLinearColor& G = Px[Y * W + X];
			const FLinearColor& E = Want[(Y >= H / 2) * 2 + (X >= W / 2)];
			++Checked;
			Wrong += !FMath::IsFinite(G.R) || !FMath::IsFinite(G.G) || !FMath::IsFinite(G.B)
				|| FMath::Abs(G.R - E.R) > .01f || FMath::Abs(G.G - E.G) > .01f || FMath::Abs(G.B - E.B) > .01f;
		}
	TestTrue(*FString::Printf(TEXT("Widget start frame shows the whole picture with UV/RGB/alpha preserved (%d wrong of %d)"), Wrong, Checked),
		Checked == (W - 2) * (H - 2) && Wrong == 0);
	auto MeanLuma = [&Px]() { double S = 0; for (const FLinearColor& C : Px) S += C.R + C.G + C.B; return Px.Num() ? S / Px.Num() : -1.0; };
	const double Start = MeanLuma();
	Widget->AdvanceForTests(.5f);
	if (!TestTrue(TEXT("Middle frame readback complete"), Read(Renderer, Target, SlateHolder.ToSharedRef(), Px))) return false;
	const double Middle = MeanLuma();
	TestTrue(*FString::Printf(TEXT("Middle frame is partially revealed (%.4f between 0 and %.4f)"), Middle, Start), Middle > 0.0 && Middle < Start);
	Widget->AdvanceForTests(.5f);
	TestEqual(TEXT("Widget completed at the end"), Widget->GetProgress(), 1.f);
	if (!TestTrue(TEXT("End frame readback complete"), Read(Renderer, Target, SlateHolder.ToSharedRef(), Px))) return false;
	auto IsExactlyRevealed = [](const TArray<FLinearColor>& Colors)
	{
		for (const FLinearColor& C : Colors)
			if (!FMath::IsFinite(C.R) || !FMath::IsFinite(C.G) || !FMath::IsFinite(C.B)
				|| C.R != 0.f || C.G != 0.f || C.B != 0.f) return false;
		return !Colors.IsEmpty();
	};
	TestTrue(TEXT("Widget end frame is finite and exactly revealed"), IsExactlyRevealed(Px));
	TestFalse(TEXT("No ticker left after the rendered transition"), Widget->HasActiveTickerForTests());
	if (bUseAuthoredBlueprint) TestFalse(TEXT("Authored Blueprint has no idle Slate widget tick"), SlateHolder->GetCanTick());

	// Rebuild then replay: release the Slate tree, take a new one, play a cover on it. The material instance and the
	// image brush must survive the rebuild and the new tree must draw the full picture again at the end.
	// Teardown: start a transition, then drop every Slate reference -> SObjectWidget destructor -> NativeDestruct.
	if (!TestTrue(TEXT("Reveal starts before teardown"), Widget->PlayReveal(Quad, 1.f))) return false;
	Widget->ReleaseSlateResources(true);
	SlateHolder.Reset();
	TestFalse(TEXT("Teardown cancelled the running transition (fails if something still holds the Slate widget)"),
		Widget->IsPlaying() || Widget->HasActiveTickerForTests());
	AddExpectedMessagePlain(TEXT("Widget is being destructed"), ELogVerbosity::Warning, EAutomationExpectedMessageFlags::Contains, 1);
	TestFalse(TEXT("Play is refused between NativeDestruct and the next NativeConstruct"), Widget->PlayCover(Quad, 1.f));
	const TSharedRef<SWidget> Rebuilt = Widget->TakeWidget();   // OnWidgetRebuilt -> NativeConstruct: playable again
	TestTrue(TEXT("Rebuilt tree still brushes the same material instance"),
		Widget->GetImageForTests() && Widget->GetImageForTests()->GetBrush().GetResourceObject() == Widget->GetMaterialInstanceForTests());
	if (!TestTrue(TEXT("Cover plays after rebuild"), Widget->PlayCover(Quad, 1.f))) return false;
	if (!TestTrue(TEXT("Rebuilt start frame readback complete"), Read(Renderer, Target, Rebuilt, Px))) return false;
	TestTrue(TEXT("Cover on the rebuilt tree starts finite and fully revealed"), IsExactlyRevealed(Px));
	Widget->AdvanceForTests(1.f);
	TestEqual(TEXT("Cover completed on the rebuilt tree"), Widget->GetProgress(), 0.f);
	if (!TestTrue(TEXT("Rebuilt end frame readback complete"), Read(Renderer, Target, Rebuilt, Px))) return false;
	Wrong = 0; Checked = 0;
	for (int32 Y = 0; Y < H; ++Y)
		for (int32 X = 0; X < W; ++X)
		{
			if (X == W / 2 - 1 || X == W / 2 || Y == H / 2 - 1 || Y == H / 2) continue;
			const FLinearColor& G = Px[Y * W + X];
			const FLinearColor& E = Want[(Y >= H / 2) * 2 + (X >= W / 2)];
			++Checked;
			Wrong += !FMath::IsFinite(G.R) || !FMath::IsFinite(G.G) || !FMath::IsFinite(G.B)
				|| FMath::Abs(G.R - E.R) > .01f || FMath::Abs(G.G - E.G) > .01f || FMath::Abs(G.B - E.B) > .01f;
		}
	TestTrue(*FString::Printf(TEXT("Rebuilt tree ends showing the whole picture again (%d wrong of %d)"), Wrong, Checked),
		Checked == (W - 2) * (H - 2) && Wrong == 0);
	TestFalse(TEXT("No ticker left after the replay"), Widget->HasActiveTickerForTests());
	if (bUseAuthoredBlueprint) TestFalse(TEXT("Rebuilt Blueprint remains idle without Slate widget tick"), Rebuilt->GetCanTick());
	return true;
}
#endif // WITH_EDITOR

#endif // WITH_DEV_AUTOMATION_TESTS
