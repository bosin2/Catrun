// Opt-in QA for the watercolor wipe UI material through the REAL Slate MD_UI path (2026-12-02, Claude).
// DrawMaterialToRenderTarget uses the canvas/base-pass path, not SlateMaterialShader, so the UI material is drawn here as
// an SImage brush by FWidgetRenderer into render targets and read back. No asset, map or widget blueprint is written.
//
// Opt-in (skips with an info line otherwise, like Catrun.LevelFlow.StageProgressCrossProcess). Needs a real RHI (-d3d12):
//   -CatrunWipeQA=/Game/UI/Transitions/CodexClaude_20261202/Run_<id>/M_UI_WatercolorWipe
//   -CatrunWipeQAOut=<absolute dir for PNGs>          (optional; visual frames over a dark stand-in "live menu")
//   -CatrunWipeQAImage=/Game/.../T_WatercolorWipe_PreviewSource   (optional; picture for the visual frames)
//   -CatrunWipeMaskOut=<absolute new directory>       (9 full-HD grayscale cover masks from the pinned runtime material)
// Contract checked on every pixel of a 64x36 RGBA16F target (EdgeStrength 0, white image => R channel == Cover):
//   Progress 0 / NaN / -0.5 -> exactly covered (1); 1 / 1.5 -> exactly revealed (0), for Seed {0,7.3} x
//   Softness {0,1e-6,.12,.6,NaN,-1}; Cover non-increasing over 21 steps; finite and in [0,1]; same Seed deterministic;
//   different Seed changes >=10% of pixels; an image with alpha .5 yields .5 when covered (alpha preserved); an
//   asymmetric 4x4 quadrant texture (R/G/B/Y, one alpha .5) lands in the matching screen quadrants at Progress 0 (UV,
//   RGB and alpha preserved) and is fully gone at 1. Every readback must succeed with exactly W*H pixels or the test stops.

#include "Misc/AutomationTest.h"

#if WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR

#include <filesystem>
#include <limits>
#include "RHIShaderPlatform.h"

#include "AssetCompilingManager.h"
#include "MaterialShared.h"
#include "UObject/UObjectGlobals.h"

#include "Engine/Texture2D.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Framework/Application/SlateApplication.h"
#include "HAL/FileManager.h"
#include "ImageUtils.h"
#include "Materials/Material.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "RenderingThread.h"
#include "Serialization/JsonSerializer.h"
#include "Slate/WidgetRenderer.h"
#include "Styling/CoreStyle.h"
#include "TextureResource.h"
#include "Widgets/Images/SImage.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/SOverlay.h"
#if WITH_EDITOR
#include "ShaderCompiler.h"
#endif

namespace CatrunWipeQA
{
	constexpr int32 W = 64, H = 36;

	struct FRooted
	{
		TArray<UObject*> Objects;
		template <class T> T* Keep(T* Object) { if (Object) { Object->AddToRoot(); Objects.Add(Object); } return Object; }
		~FRooted() { for (UObject* Object : Objects) if (IsValid(Object)) Object->RemoveFromRoot(); }
	};

	UTextureRenderTarget2D* MakeTarget(FRooted& Root, int32 X, int32 Y, bool bFloat)
	{
		auto* Target = Root.Keep(NewObject<UTextureRenderTarget2D>(GetTransientPackage()));
		Target->ClearColor = FLinearColor::Transparent;
		Target->bAutoGenerateMips = false;
		if (bFloat) Target->InitCustomFormat(X, Y, PF_FloatRGBA, true);
		// The visual Slate renderer encodes sRGB itself; an sRGB RTV would encode it a second time.
		else Target->InitCustomFormat(X, Y, PF_B8G8R8A8, true);
		Target->UpdateResourceImmediate(true);
		return Target;
	}

	// Native equivalent of UAutomationBlueprintFunctionLibrary::FinishLoadingBeforeScreenshot (UE 5.8 cpp 702-728):
	// async loading, remaining material jobs, all asset/shader compilation, texture streaming, then the render thread
	// (FWidgetRenderer draws synchronously and is read back on the game thread). Tick counts prove nothing.
	void FinishShaders()
	{
		FlushAsyncLoading();
		if (!FPlatformProperties::RequiresCookedData())
		{
			UMaterialInterface::SubmitRemainingJobsForWorld(nullptr);
			FAssetCompilingManager::Get().FinishAllCompilation();
#if WITH_EDITOR
			if (GShaderCompilingManager) GShaderCompilingManager->FinishAllCompilation();
#endif
		}
		UTexture::ForceUpdateTextureStreaming();
		FlushRenderingCommands();
	}

	// True only when the UI material has a complete, finished shader map at the running feature level, i.e. Slate will
	// not substitute the default (checker) material for the first draw.
	bool ShaderReady(UMaterialInterface* Material, FString& Why)
	{
		const UMaterial* Base = Material ? Material->GetMaterial() : nullptr;
		// UE 5.8 UMaterial::GetMaterialResource needs an EShaderPlatform (Material.h:1313); the ERHIFeatureLevel interface
		// overload is a deprecated final NULL stub. Same call as Material.cpp uses with GMaxRHIShaderPlatform.
		const FMaterialResource* Res = Base ? Base->GetMaterialResource(GMaxRHIShaderPlatform) : nullptr;
		if (!Res) { Why = TEXT("no material resource for the running shader platform"); return false; }
		if (!Res->IsCompilationFinished()) { Why = TEXT("compilation not finished"); return false; }
		if (!Res->GetGameThreadShaderMap() || !Res->IsGameThreadShaderMapComplete()) { Why = TEXT("shader map missing or incomplete"); return false; }
		if (Res->GetCompileErrors().Num() > 0) { Why = FString::Join(Res->GetCompileErrors(), TEXT(" | ")); return false; }
		return true;
	}

	// Draws and reads back. False unless the readback succeeded with exactly SizeX*SizeY pixels; callers stop on false
	// (an empty or short array would otherwise pass every per-pixel loop vacuously).
	bool Draw(FWidgetRenderer& Renderer, UTextureRenderTarget2D* Target, const TSharedRef<SWidget>& Widget, TArray<FLinearColor>& Pixels)
	{
		Pixels.Reset();
		Renderer.DrawWidget(Target, Widget, FVector2D(Target->SizeX, Target->SizeY), 0.f);
		FlushRenderingCommands();
		FTextureRenderTargetResource* Resource = Target->GameThread_GetRenderTargetResource();
		return Resource && Resource->ReadLinearColorPixels(Pixels) && Pixels.Num() == Target->SizeX * Target->SizeY;
	}

	void SetScalars(UMaterialInstanceDynamic* Mid, float Progress, float Softness, float Seed, float EdgeStrength)
	{
		Mid->SetScalarParameterValue(TEXT("Progress"), Progress);
		Mid->SetScalarParameterValue(TEXT("Softness"), Softness);
		Mid->SetScalarParameterValue(TEXT("Seed"), Seed);
		Mid->SetScalarParameterValue(TEXT("EdgeStrength"), EdgeStrength);
	}

	constexpr TCHAR MaskMaterial[] = TEXT("/Game/UI/Transitions/CodexClaude_20261202/Run_20261202_220745_cd552ed1/M_UI_WatercolorWipe.M_UI_WatercolorWipe");

	bool ExportCoverMasks(FAutomationTestBase& Test, const FString& Directory, FRooted& Root,
		UMaterialInterface* Material, UMaterialInstanceDynamic* Mid, FWidgetRenderer& Renderer)
	{
		constexpr int32 Width = 1920, Height = 1080, Count = Width * Height;
		const std::filesystem::path OutputPath(*Directory);
		if (!Test.TestTrue(TEXT("Mask export requires an absolute directory path"), OutputPath.is_absolute()) ||
			!Test.TestEqual(TEXT("Mask export uses the runtime wipe material"), Material->GetPathName(), FString(MaskMaterial)))
			return false;

		UTexture* White = Root.Keep(LoadObject<UTexture>(nullptr, TEXT("/Engine/EngineResources/WhiteSquareTexture")));
		if (!Test.TestNotNull(TEXT("Opaque white mask input loads"), White)) return false;
		Mid->SetTextureParameterValue(TEXT("Image"), White);
		FinishShaders();
		if (!Test.TestTrue(TEXT("Mask MID uses the requested white texture"), Mid->K2_GetTextureParameterValue(TEXT("Image")) == White)) return false;
		FSlateBrush MaskBrush;
		MaskBrush.SetResourceObject(Mid);
		MaskBrush.ImageSize = FVector2D(Width, Height);
		MaskBrush.DrawAs = ESlateBrushDrawType::Image;
		const TSharedRef<SWidget> MaskWidget = SNew(SImage).Image(&MaskBrush);
		UTextureRenderTarget2D* Target = MakeTarget(Root, Width, Height, true);

		// create_directories returns true only to the caller that creates the final directory.
		// Failed exports keep their partial output and have no completed receipt.
		std::error_code DirectoryError;
		if (!std::filesystem::create_directories(OutputPath, DirectoryError))
		{
			Test.AddError(FString::Printf(TEXT("Mask directory already exists or could not be created: %s"), *Directory));
			return false;
		}
		TArray<float> Previous;
		Previous.SetNumUninitialized(Count);
		TArray<uint8> Gray;
		Gray.SetNumUninitialized(Count);
		TArray<FLinearColor> Pixels;
		TArray<TSharedPtr<FJsonValue>> Frames;
		for (int32 Frame = 0; Frame <= 8; ++Frame)
		{
			const float T = Frame / 8.f;
			const float P = T * T * (3.f - 2.f * T); // Native Reveal with no custom easing curve.
			SetScalars(Mid, P, .12f, 0.f, 0.f);
			if (!Test.TestTrue(TEXT("Mask MID scalar parameters match the requested sample"),
				Mid->K2_GetScalarParameterValue(TEXT("Progress")) == P && Mid->K2_GetScalarParameterValue(TEXT("Softness")) == .12f &&
				Mid->K2_GetScalarParameterValue(TEXT("Seed")) == 0.f && Mid->K2_GetScalarParameterValue(TEXT("EdgeStrength")) == 0.f))
				return false;
			if (!Draw(Renderer, Target, MaskWidget, Pixels))
			{
				Test.AddError(FString::Printf(TEXT("Mask frame %d: incomplete Slate readback (%d/%d)"), Frame, Pixels.Num(), Count));
				return false;
			}
			uint8 Min = 255, Max = 0;
			int64 Sum = 0;
			for (int32 I = 0; I < Count; ++I)
			{
				const float Cover = Pixels[I].R;
				if (!FMath::IsFinite(Cover) || Cover < 0.f || Cover > 1.f || (Frame > 0 && Cover > Previous[I]) ||
					(Frame == 0 && Cover != 1.f) || (Frame == 8 && Cover != 0.f))
				{
					Test.AddError(FString::Printf(TEXT("Mask frame %d pixel (%d,%d): invalid linear cover %f (previous %f)"),
						Frame, I % Width, I / Width, Cover, Frame > 0 ? Previous[I] : 1.f));
					return false;
				}
				Previous[I] = Cover;
				const uint8 Byte = static_cast<uint8>(FMath::RoundToInt(255.f * Cover));
				Gray[I] = Byte;
				Min = FMath::Min(Min, Byte);
				Max = FMath::Max(Max, Byte);
				Sum += Byte;
			}
			if (Frame == 4 && !Test.TestTrue(TEXT("Midpoint cover varies spatially after G8 quantization"), Min < Max)) return false;

			const FString Name = FString::Printf(TEXT("cover_%02d.png"), Frame);
			const FString File = FPaths::Combine(Directory, Name);
			const FImageView GrayView(Gray.GetData(), Width, Height, 1, ERawImageFormat::G8, EGammaSpace::Linear);
			TArray64<uint8> Png;
			if (!FImageUtils::CompressImage(Png, TEXT("png"), GrayView) ||
				!FFileHelper::SaveArrayToFile(Png, *File, &IFileManager::Get(), FILEWRITE_NoReplaceExisting))
			{
				Test.AddError(FString::Printf(TEXT("Failed to encode or save mask %s"), *File));
				return false;
			}
			FImage Saved;
			if (!FImageUtils::LoadImage(*File, Saved) || Saved.Format != ERawImageFormat::G8 ||
				Saved.SizeX != Width || Saved.SizeY != Height || Saved.RawData.Num() != Count ||
				FMemory::Memcmp(Saved.RawData.GetData(), Gray.GetData(), Count) != 0)
			{
				Test.AddError(FString::Printf(TEXT("Saved mask did not round-trip as the exact linear cover bytes: %s"), *File));
				return false;
			}
			const TSharedRef<FJsonObject> Stats = MakeShared<FJsonObject>();
			Stats->SetNumberField(TEXT("index"), Frame);
			Stats->SetStringField(TEXT("file"), Name);
			Stats->SetNumberField(TEXT("t"), T);
			Stats->SetNumberField(TEXT("progress"), P);
			Stats->SetNumberField(TEXT("g8_min"), Min);
			Stats->SetNumberField(TEXT("g8_max"), Max);
			Stats->SetNumberField(TEXT("g8_mean"), static_cast<double>(Sum) / Count);
			Frames.Add(MakeShared<FJsonValueObject>(Stats));
		}
		const TSharedRef<FJsonObject> Receipt = MakeShared<FJsonObject>();
		Receipt->SetStringField(TEXT("material"), Material->GetPathName());
		Receipt->SetStringField(TEXT("Image"), White->GetPathName());
		Receipt->SetNumberField(TEXT("Seed"), Mid->K2_GetScalarParameterValue(TEXT("Seed")));
		Receipt->SetNumberField(TEXT("Softness"), Mid->K2_GetScalarParameterValue(TEXT("Softness")));
		Receipt->SetNumberField(TEXT("EdgeStrength"), Mid->K2_GetScalarParameterValue(TEXT("EdgeStrength")));
		Receipt->SetNumberField(TEXT("width"), Width);
		Receipt->SetNumberField(TEXT("height"), Height);
		Receipt->SetNumberField(TEXT("pixels_checked_per_frame"), Count);
		Receipt->SetStringField(TEXT("encoding"), TEXT("PNG G8, round(255 * PF_FloatRGBA linear R), 255=covered, 0=revealed"));
		Receipt->SetStringField(TEXT("sampling"), TEXT("Reveal; t=index/8; progress=t*t*(3-2*t); zero-based temporal order"));
		Receipt->SetArrayField(TEXT("frames"), MoveTemp(Frames));
		FString Json;
		const FString ReceiptFile = FPaths::Combine(Directory, TEXT("receipt.json"));
		return Test.TestTrue(TEXT("Mask export receipt written after all nine decoded PNGs matched"),
			FJsonSerializer::Serialize(Receipt, TJsonWriterFactory<>::Create(&Json)) &&
			FFileHelper::SaveStringToFile(Json, *ReceiptFile, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM,
				&IFileManager::Get(), FILEWRITE_NoReplaceExisting));
	}
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunWatercolorWipeSlateTest, "Catrun.QA.WatercolorWipe.SlateUIPathContract",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunWatercolorWipeSlateTest::RunTest(const FString&)
{
	using namespace CatrunWipeQA;
	FString MaterialPath, OutDir, ImagePath, MaskDir;
	const bool bExportMasks = FParse::Value(FCommandLine::Get(), TEXT("CatrunWipeMaskOut="), MaskDir);
	if (FParse::Param(FCommandLine::Get(), TEXT("CatrunWipeMaskOut")) || (bExportMasks && MaskDir.IsEmpty()))
	{
		AddError(TEXT("Supply -CatrunWipeMaskOut=<absolute new directory> for mask export."));
		return false;
	}
	if (bExportMasks) MaterialPath = MaskMaterial;
	if (!FParse::Value(FCommandLine::Get(), TEXT("CatrunWipeQA="), MaterialPath) && !bExportMasks)
	{
		AddInfo(TEXT("Skipped: watercolor wipe Slate QA requires -CatrunWipeQA=<UI material path> and a real RHI."));
		return true;
	}
	FParse::Value(FCommandLine::Get(), TEXT("CatrunWipeQAOut="), OutDir);
	FParse::Value(FCommandLine::Get(), TEXT("CatrunWipeQAImage="), ImagePath);
	if (!TestTrue(TEXT("Slate is initialized (run with a real RHI, not -nullrhi)"), FSlateApplication::IsInitialized() && FApp::CanEverRender()))
		return false;

	FRooted Root;
	UMaterialInterface* Material = Root.Keep(LoadObject<UMaterialInterface>(nullptr, *MaterialPath));
	if (!TestNotNull(TEXT("UI material loads"), Material)) return false;
	if (!TestTrue(TEXT("Material domain is User Interface"), Material->GetMaterial() && Material->GetMaterial()->MaterialDomain == MD_UI))
		return false;
	UMaterialInstanceDynamic* Mid = Root.Keep(UMaterialInstanceDynamic::Create(Material, GetTransientPackage()));
	if (!TestNotNull(TEXT("Runtime MID"), Mid)) return false;

	FSlateBrush Brush;
	Brush.SetResourceObject(Mid);
	Brush.ImageSize = FVector2D(W, H);
	Brush.DrawAs = ESlateBrushDrawType::Image;
	const TSharedRef<SWidget> Image = SNew(SImage).Image(&Brush);
	UTextureRenderTarget2D* Target = MakeTarget(Root, W, H, true);
	FWidgetRenderer Renderer(false, true);
	SetScalars(Mid, .5f, .12f, 0.f, 0.f);
	FinishShaders();   // after brush + MID exist, before any DrawWidget/readback
	FString NotReady;
	if (!TestTrue(TEXT("UI material shader map is complete before the first Slate draw"), ShaderReady(Material, NotReady)))
	{
		AddError(NotReady);
		return false;
	}

	const float NaN = std::numeric_limits<float>::quiet_NaN();
	int32 Failures = 0, Draws = 0;
	auto Report = [&](bool bOk, const FString& What) { if (!bOk && Failures++ < 40) AddError(What); };
	for (float Seed : {0.f, 7.3f})
	{
		for (float Soft : {0.f, 1e-6f, .12f, .6f, NaN, -1.f})
		{
			TArray<float> Prev;
			const FString Key = FString::Printf(TEXT("seed %.1f soft %f"), Seed, Soft);
			auto Run = [&](float P, TArray<float>& Cover) -> bool
			{
				SetScalars(Mid, P, Soft, Seed, 0.f);
				TArray<FLinearColor> Px;
				++Draws;
				if (!Draw(Renderer, Target, Image, Px))
				{
					AddError(FString::Printf(TEXT("%s p=%f: Slate readback failed or returned %d of %d pixels"), *Key, P, Px.Num(), W * H));
					return false;
				}
				Cover.Reset(Px.Num());
				for (const FLinearColor& C : Px) Cover.Add(C.R);
				return true;
			};
			for (int32 Step = 0; Step <= 20; ++Step)
			{
				const float P = Step / 20.f;
				TArray<float> Cover;
				if (!Run(P, Cover)) return false;
				for (float V : Cover) Report(FMath::IsFinite(V) && V >= -1e-4f && V <= 1.f + 1e-4f, Key + TEXT(": value outside [0,1]"));
				if (Step == 0) for (float V : Cover) Report(V == 1.f, FString::Printf(TEXT("%s p=0: not exactly covered (%f)"), *Key, V));
				if (Step == 20) for (float V : Cover) Report(V == 0.f, FString::Printf(TEXT("%s p=1: not exactly revealed (%f)"), *Key, V));
				if (Step > 0 && !TestEqual(TEXT("Monotonic comparison has the full previous frame"), Prev.Num(), Cover.Num())) return false;
				if (Step > 0)
					for (int32 I = 0; I < Cover.Num(); ++I) Report(Cover[I] <= Prev[I] + 1e-3f, FString::Printf(TEXT("%s p=%.2f: cover increased"), *Key, P));
				Prev = Cover;
			}
			for (float P : {NaN, -.5f, 1.5f})
			{
				TArray<float> Cover;
				if (!Run(P, Cover)) return false;
				const float Want = P > 1.f ? 0.f : 1.f;   // NaN > 1 is false -> covered
				for (float V : Cover) Report(V == Want, FString::Printf(TEXT("%s p=%f: expected exactly %.0f"), *Key, P, Want));
			}
		}
	}
	auto Snapshot = [&](float Seed, TArray<FLinearColor>& Out) { SetScalars(Mid, .5f, .12f, Seed, 0.f); ++Draws; return Draw(Renderer, Target, Image, Out); };
	TArray<FLinearColor> A, B, C;
	if (!TestTrue(TEXT("Determinism readbacks are complete"), Snapshot(0.f, A) && Snapshot(0.f, B) && Snapshot(7.3f, C))) return false;
	bool bSame = true;
	int32 Diff = 0;
	for (int32 I = 0; bSame && I < A.Num(); ++I) bSame = A[I].R == B[I].R;
	for (int32 I = 0; I < FMath::Min(A.Num(), C.Num()); ++I) Diff += FMath::Abs(A[I].R - C[I].R) > 1e-3f;
	TestTrue(TEXT("Same seed renders identical pixels"), bSame);
	TestTrue(TEXT("A different seed changes at least 10% of pixels"), A.Num() > 0 && Diff * 10 >= A.Num());

	// Image alpha is preserved: a white texture with alpha .5 => covered output .5, revealed 0.
	UTexture2D* Half = Root.Keep(UTexture2D::CreateTransient(2, 2, PF_B8G8R8A8));
	if (TestNotNull(TEXT("Transient alpha texture"), Half))
	{
		FColor* Data = static_cast<FColor*>(Half->GetPlatformData()->Mips[0].BulkData.Lock(LOCK_READ_WRITE));
		for (int32 I = 0; I < 4; ++I) Data[I] = FColor(255, 255, 255, 128);
		Half->GetPlatformData()->Mips[0].BulkData.Unlock();
		Half->SRGB = false;
		Half->UpdateResource();
		Mid->SetTextureParameterValue(TEXT("Image"), Half);
		FinishShaders();   // new texture resource before drawing
		SetScalars(Mid, 0.f, .12f, 0.f, 0.f);
		float Max = 0, Min = 1;
		TArray<FLinearColor> Px;
		if (!TestTrue(TEXT("Alpha readback complete"), Draw(Renderer, Target, Image, Px))) return false;
		for (const FLinearColor& P : Px) { Max = FMath::Max(Max, P.R); Min = FMath::Min(Min, P.R); }
		TestTrue(FString::Printf(TEXT("Covered output follows image alpha .5 (got %.4f..%.4f)"), Min, Max), FMath::Abs(Min - 128.f / 255.f) < .01f && FMath::Abs(Max - 128.f / 255.f) < .01f);
		SetScalars(Mid, 1.f, .12f, 0.f, 0.f);
		if (!TestTrue(TEXT("Alpha readback complete (revealed)"), Draw(Renderer, Target, Image, Px))) return false;
		bool bRevealed = true;
		for (const FLinearColor& P : Px)
			bRevealed &= FMath::IsFinite(P.R) && FMath::IsFinite(P.G) && FMath::IsFinite(P.B)
				&& P.R == 0.f && P.G == 0.f && P.B == 0.f;
		TestTrue(TEXT("Revealed output is finite and exactly 0 with an alpha image"), bRevealed);
		Draws += 2;
	}
	// Original image UV / RGB / alpha mapping through Slate: asymmetric 4x4 texture, nearest filter, linear (not sRGB).
	// Quadrants (texture row 0 = top): TL red, TR green, BL blue, BR yellow with alpha .5. At Progress 0 (Cover 1,
	// Edge 0) the linear target must show each colour premultiplied by its alpha in the matching screen quadrant
	// (UV not flipped/mirrored/rotated); at Progress 1 every pixel is 0. Seam rows/columns are excluded.
	UTexture2D* Quad = Root.Keep(UTexture2D::CreateTransient(4, 4, PF_B8G8R8A8));
	if (!TestNotNull(TEXT("Transient quadrant texture"), Quad)) return false;
	{
		const FColor TL(255, 0, 0, 255), TR(0, 255, 0, 255), BL(0, 0, 255, 255), BR(255, 255, 0, 128);
		FColor* Data = static_cast<FColor*>(Quad->GetPlatformData()->Mips[0].BulkData.Lock(LOCK_READ_WRITE));
		for (int32 Y = 0; Y < 4; ++Y)
			for (int32 X = 0; X < 4; ++X)
				Data[Y * 4 + X] = Y < 2 ? (X < 2 ? TL : TR) : (X < 2 ? BL : BR);
		Quad->GetPlatformData()->Mips[0].BulkData.Unlock();
		Quad->SRGB = false;
		Quad->Filter = TF_Nearest;
		Quad->UpdateResource();
		Mid->SetTextureParameterValue(TEXT("Image"), Quad);
		FinishShaders();   // new texture resource before drawing
		const FLinearColor Want[4] = {FLinearColor(1, 0, 0), FLinearColor(0, 1, 0), FLinearColor(0, 0, 1), FLinearColor(128.f / 255.f, 128.f / 255.f, 0)};
		TArray<FLinearColor> Px;
		SetScalars(Mid, 0.f, .12f, 0.f, .35f);   // EdgeStrength non-zero on purpose: Edge must be 0 at Progress 0
		if (!TestTrue(TEXT("Quadrant readback complete"), Draw(Renderer, Target, Image, Px))) return false;
		int32 Checked = 0, Wrong = 0;
		for (int32 Y = 0; Y < H; ++Y)
			for (int32 X = 0; X < W; ++X)
			{
				if (X == W / 2 - 1 || X == W / 2 || Y == H / 2 - 1 || Y == H / 2) continue;
				const FLinearColor& Got = Px[Y * W + X];
				const FLinearColor& Exp = Want[(Y >= H / 2) * 2 + (X >= W / 2)];
				++Checked;
				if (!FMath::IsFinite(Got.R) || !FMath::IsFinite(Got.G) || !FMath::IsFinite(Got.B)
					|| FMath::Abs(Got.R - Exp.R) > .01f || FMath::Abs(Got.G - Exp.G) > .01f || FMath::Abs(Got.B - Exp.B) > .01f)
					if (Wrong++ < 8) AddError(FString::Printf(TEXT("UV/RGB/alpha mapping at (%d,%d): got %s want %s"), X, Y, *Got.ToString(), *Exp.ToString()));
			}
		TestTrue(FString::Printf(TEXT("Original image UV, RGB and alpha preserved through Slate (%d pixels checked, %d wrong)"), Checked, Wrong),
			Checked == (W - 2) * (H - 2) && Wrong == 0);
		SetScalars(Mid, 1.f, .12f, 0.f, .35f);
		if (!TestTrue(TEXT("Quadrant readback complete (revealed)"), Draw(Renderer, Target, Image, Px))) return false;
		bool bRevealed = true;
		for (const FLinearColor& P : Px)
			bRevealed &= FMath::IsFinite(P.R) && FMath::IsFinite(P.G) && FMath::IsFinite(P.B)
				&& P.R == 0.f && P.G == 0.f && P.B == 0.f;
		TestTrue(TEXT("Quadrant picture finite and exactly revealed at Progress 1"), bRevealed);
		Draws += 2;
	}
	AddInfo(FString::Printf(TEXT("Watercolor wipe Slate QA: %d draws of %dx%d, %d contract failures"), Draws, W, H, Failures));
	TestEqual(TEXT("Contract failures on the Slate UI path"), Failures, 0);

	// Visual frames through the same Slate path (preview evidence, not a numeric gate).
	if (!OutDir.IsEmpty())
	{
		IFileManager::Get().MakeDirectory(*OutDir, true);
		// Never silently reuse the previous alpha/quadrant fixture as a visual result.
		const FString VisualImagePath = ImagePath.IsEmpty() ? TEXT("/Engine/EngineResources/WhiteSquareTexture") : ImagePath;
		UTexture* Picture = Root.Keep(LoadObject<UTexture>(nullptr, *VisualImagePath));
		if (!TestNotNull(TEXT("Requested visual image loads"), Picture)) return false;
		Mid->SetTextureParameterValue(TEXT("Image"), Picture);
		FinishShaders();   // picture fully streamed before the visual frames
		const TSharedRef<SWidget> Framed = SNew(SOverlay)
			+ SOverlay::Slot()[SNew(SBorder).BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush")).BorderBackgroundColor(FLinearColor(.02f, .025f, .05f, 1.f))]
			+ SOverlay::Slot()[SNew(SImage).Image(&Brush)];
		Brush.ImageSize = FVector2D(960, 540);
		UTextureRenderTarget2D* Vis = MakeTarget(Root, 960, 540, false);
		FWidgetRenderer Gamma(true, true);
		for (float P : {0.f, .2f, .35f, .5f, .65f, .8f, 1.f})
		{
			SetScalars(Mid, P, .12f, 0.f, .35f);
			Gamma.DrawWidget(Vis, Framed, FVector2D(960, 540), 0.f);
			FlushRenderingCommands();
			TArray<FColor> Pixels;
			if (!TestTrue(TEXT("Visual readback succeeds with every pixel"),
				Vis->GameThread_GetRenderTargetResource()->ReadPixels(Pixels) && Pixels.Num() == 960 * 540)) return false;
			if (P == 1.f)
			{
				// Original linear stand-in background encoded exactly once, not double-gamma gray.
				const FColor Expected = FLinearColor(.02f, .025f, .05f, 1.f).ToFColorSRGB();
				bool bCorrectBackground = true;
				for (const FColor& Pixel : Pixels)
					bCorrectBackground &= FMath::Abs(int32(Pixel.R) - int32(Expected.R)) <= 1
						&& FMath::Abs(int32(Pixel.G) - int32(Expected.G)) <= 1
						&& FMath::Abs(int32(Pixel.B) - int32(Expected.B)) <= 1;
				TestTrue(TEXT("Revealed visual background is encoded to sRGB exactly once"), bCorrectBackground);
			}
			for (FColor& Px : Pixels) Px.A = 255;
			const FString File = FPaths::Combine(OutDir, FString::Printf(TEXT("slate_wipe_p%03d.png"), FMath::RoundToInt(P * 100)));
			TestTrue(*FString::Printf(TEXT("Saved %s"), *File), Pixels.Num() == 960 * 540 && FImageUtils::SaveImageByExtension(*File, FImageView(Pixels.GetData(), 960, 540, EGammaSpace::sRGB)));
		}
	}
	if (bExportMasks) return !HasAnyErrors() && ExportCoverMasks(*this, MaskDir, Root, Material, Mid, Renderer);
	return true;
}

#endif
