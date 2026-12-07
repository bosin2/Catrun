#include "CatrunEpilogueWidget.h"
#include "CatrunWatercolorTransitionWidget.h"
#include "LevelFlow/CatrunCinematicFlowComponent.h"
#include "Blueprint/WidgetTree.h"
#include "Components/Image.h"
#include "Components/Overlay.h"
#include "Components/OverlaySlot.h"
#include "Engine/Texture2D.h"
#include "Materials/Material.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "MediaSource.h"
#include "MediaPlayer.h"
#include "MediaTexture.h"
#include "MediaSoundComponent.h"
#include "GameFramework/PlayerController.h"
#include "Input/Reply.h"
#include "InputCoreTypes.h"
#if WITH_EDITOR
#include "Slate/WidgetRenderer.h"
#include "Engine/TextureRenderTarget2D.h"
#include "RenderingThread.h"
#endif

FString UCatrunEpilogueWidget::GetPresentationPhase() const
{
    switch (Phase)
    {
        case EPhase::Idle:return TEXT("Idle");
        case EPhase::Loading:return TEXT("Loading");
        case EPhase::Movie:return TEXT("Movie");
        case EPhase::Cover:return TEXT("Cover");
        case EPhase::Pictures:return TEXT("Pictures");
        case EPhase::Complete:return TEXT("Complete");
    }
    return TEXT("Unknown");
}
float UCatrunEpilogueWidget::GetMediaSeconds() const
{
    return Player?static_cast<float>(Player->GetTime().GetTotalSeconds()):-1.f;
}
#if WITH_EDITOR
UTextureRenderTarget2D* UCatrunEpilogueWidget::CaptureDiagnosticSlate(FIntPoint Size)
{
    if (!IsInGameThread() || !IsInViewport() || HasAnyFlags(RF_BeginDestroyed | RF_FinishDestroyed)
        || Size.X<1 || Size.Y<1 || Size.X>1920 || Size.Y>1080)return nullptr;
    FWidgetRenderer Renderer(true,true);
    UTextureRenderTarget2D* Target=Renderer.DrawWidget(TakeWidget(),FVector2D(Size));
    FlushRenderingCommands();
    return Target;
}
#endif

TSharedRef<SWidget> UCatrunEpilogueWidget::RebuildWidget()
{
    if (!WidgetTree->RootWidget)
    {
        auto* Overlay=WidgetTree->ConstructWidget<UOverlay>(UOverlay::StaticClass(),TEXT("EpilogueLayers"));
        WidgetTree->RootWidget=Overlay;
        Back=WidgetTree->ConstructWidget<UImage>(UImage::StaticClass(),TEXT("PreviousPicture"));
        Front=WidgetTree->ConstructWidget<UImage>(UImage::StaticClass(),TEXT("CurrentPicture"));
        Wipe=CreateWidget<UCatrunWatercolorTransitionWidget>(GetOwningPlayer());
        for (UWidget* Child : {static_cast<UWidget*>(Back),static_cast<UWidget*>(Front),static_cast<UWidget*>(Wipe)})
        {
            auto* LayerSlot=Overlay->AddChildToOverlay(Child);
            LayerSlot->SetHorizontalAlignment(HAlign_Fill);LayerSlot->SetVerticalAlignment(VAlign_Fill);
        }
        Back->SetVisibility(ESlateVisibility::Collapsed);Front->SetVisibility(ESlateVisibility::Collapsed);
        Wipe->SetVisibility(ESlateVisibility::Collapsed);
    }
    SetIsFocusable(true);
    return Super::RebuildWidget();
}
bool UCatrunEpilogueWidget::ValidateContent(ECatrunEnding Ending,FText& Failure) const
{
    const auto& Images=Ending==ECatrunEnding::Leave?LeavePictures:StayPictures;
    if ((Ending!=ECatrunEnding::Leave && Ending!=ECatrunEnding::Stay) || Images.Num()<3 || Images.Num()>5
        || Images.Contains(nullptr) || !WipeMaterial || !WipeMaterial->GetMaterial()
        || WipeMaterial->GetMaterial()->MaterialDomain!=MD_UI || !FMath::IsFinite(PictureSeconds) || PictureSeconds<1 || PictureSeconds>10)
    {Failure=FText::FromString(TEXT("Epilogue requires authored images, UI watercolor material and finite picture duration."));return false;}
    UTexture* Texture=nullptr;
    if (Ending==ECatrunEnding::Leave && (!LeaveDayMovie || !LeaveDayMovie->Validate() || !MovieMaterial
        || !MovieMaterial->GetMaterial() || MovieMaterial->GetMaterial()->MaterialDomain!=MD_UI
        || !MovieMaterial->GetTextureParameterValue(FMaterialParameterInfo(TEXT("MediaTexture")),Texture)))
    {Failure=FText::FromString(TEXT("Leave ending requires the actual field-day movie and MediaTexture UI material."));return false;}
    Failure=FText::GetEmpty();return true;
}
bool UCatrunEpilogueWidget::StartEpilogue(UCatrunCinematicFlowComponent* Flow,int32 PlaybackId,ECatrunEnding Ending,FText& Failure)
{
    if (Phase!=EPhase::Idle || !IsInViewport() || !Back || !Front || !Wipe || !IsValid(GetOwningPlayer()) || !IsValid(Flow)
        || Flow->GetPhase()!=ECatrunCinematicPhase::Epilogue || Flow->GetPlaybackId()!=PlaybackId || Flow->GetEnding()!=Ending)
    {Failure=FText::FromString(TEXT("Epilogue must start from the matching live ending phase."));return false;}
    if (!ValidateContent(Ending,Failure) || !Wipe->SetWipeMaterial(WipeMaterial)) return false;
    OwnerFlow=Flow;Id=PlaybackId;Index=0;Elapsed=Stalled=0;LastMovieTime=-1;
    Pictures=Ending==ECatrunEnding::Leave?LeavePictures:StayPictures;
    UE_LOG(LogTemp,Display,TEXT("CatrunEpilogue start id=%d ending=%d pictures=%d hold=%.2f"),Id,static_cast<int32>(Ending),Pictures.Num(),PictureSeconds);
    SetKeyboardFocus();
    if (Ending==ECatrunEnding::Stay) {StartPictures();return Phase!=EPhase::Idle;}
    // Child Slate construction makes the transition visible; keep its blank image
    // hidden until StartPictures explicitly begins the cover.
    Wipe->SetVisibility(ESlateVisibility::Collapsed);
    Player=NewObject<UMediaPlayer>(this);Player->PlayOnOpen=false;Player->SetLooping(false);
    MediaSound=NewObject<UMediaSoundComponent>(GetOwningPlayer());
    MediaSound->bIsUISound=true;MediaSound->SetMediaPlayer(Player);
    MediaSound->RegisterComponent();MediaSound->Activate(true);
    MediaTexture=NewObject<UMediaTexture>(this);MediaTexture->NewStyleOutput=true;
    MediaTexture->SetMediaPlayer(Player);MediaTexture->UpdateResource();
    MovieMID=UMaterialInstanceDynamic::Create(MovieMaterial,this);MovieMID->SetTextureParameterValue(TEXT("MediaTexture"),MediaTexture);
    Front->SetBrushFromMaterial(MovieMID);Front->SetVisibility(ESlateVisibility::HitTestInvisible);Front->SetRenderOpacity(1);
    Player->OnMediaOpened.AddUniqueDynamic(this,&ThisClass::MediaOpened);
    Player->OnMediaOpenFailed.AddUniqueDynamic(this,&ThisClass::MediaFailed);
    Player->OnEndReached.AddUniqueDynamic(this,&ThisClass::MediaEnded);
    Player->OnMediaClosed.AddUniqueDynamic(this,&ThisClass::MediaClosed);
    Phase=EPhase::Loading;
    if (!Player->OpenSource(LeaveDayMovie)) {Fail(TEXT("Field-day media could not open."));return false;}
    return Phase!=EPhase::Idle;
}
void UCatrunEpilogueWidget::MediaOpened(FString)
{
    if (Phase!=EPhase::Loading || !Player)return;
    Phase=EPhase::Movie;Elapsed=0;
    UE_LOG(LogTemp,Display,TEXT("CatrunEpilogue movie opened id=%d"),Id);
    if (!Player->Play())Fail(TEXT("Field-day media could not play."));
}
void UCatrunEpilogueWidget::MediaFailed(FString){if (!bClosing)Fail(TEXT("Field-day media failed."));}
void UCatrunEpilogueWidget::MediaClosed(){if (!bClosing && (Phase==EPhase::Loading || Phase==EPhase::Movie))Fail(TEXT("Field-day media closed early."));}
void UCatrunEpilogueWidget::MediaEnded()
{
    if (Phase==EPhase::Movie)
    {
        UE_LOG(LogTemp,Display,TEXT("CatrunEpilogue movie ended id=%d time=%.3f"),Id,GetMediaSeconds());
        StartPictures();
    }
}
void UCatrunEpilogueWidget::StartPictures()
{
    Phase=EPhase::Cover;Elapsed=0;
    UE_LOG(LogTemp,Display,TEXT("CatrunEpilogue cover id=%d"),Id);
    Wipe->SetVisibility(ESlateVisibility::HitTestInvisible);
    if (!Wipe->PlayCover(Pictures[0],1.f,17.f))Fail(TEXT("Epilogue watercolor transition failed."));
}
void UCatrunEpilogueWidget::NativeTick(const FGeometry& Geometry,float Dt)
{
    Super::NativeTick(Geometry,Dt);
    if (Phase==EPhase::Idle || Phase==EPhase::Complete || !FMath::IsFinite(Dt) || Dt<0)return;
    if (!OwnerFlow.IsValid() || OwnerFlow->GetPlaybackId()!=Id || OwnerFlow->GetPhase()!=ECatrunCinematicPhase::Epilogue)
    {CancelEpilogue();return;}
    Elapsed+=Dt;
    if (Phase==EPhase::Loading && Elapsed>30) {Fail(TEXT("Field-day media load timeout."));return;}
    if (Phase==EPhase::Movie)
    {
        const float T=Player?Player->GetTime().GetTotalSeconds():-1;
        Stalled=T>LastMovieTime?0:Stalled+Dt;LastMovieTime=T;
        if (!Player || Player->HasError() || Stalled>30)Fail(TEXT("Field-day media stopped advancing."));
    }
    else if (Phase==EPhase::Cover && !Wipe->IsPlaying())
    {
        if (Wipe->GetProgress()>.001f){Fail(TEXT("Epilogue watercolor transition was interrupted."));return;}
        CloseMedia();Front->SetBrushFromTexture(Pictures[0]);Front->SetVisibility(ESlateVisibility::HitTestInvisible);
        Wipe->SetVisibility(ESlateVisibility::Collapsed);Phase=EPhase::Pictures;Elapsed=0;
        UE_LOG(LogTemp,Display,TEXT("CatrunEpilogue picture id=%d index=%d"),Id,Index);
    }
    else if (Phase==EPhase::Pictures)
    {
        Front->SetRenderOpacity(Index==0?1:FMath::Clamp(Elapsed/.3f,0.f,1.f));
        Front->SetRenderScale(FVector2D(1.f+.025f*FMath::Clamp(Elapsed/PictureSeconds,0.f,1.f)));
        if (Elapsed>=PictureSeconds)
        {
            if (Index+1==Pictures.Num()){Complete();return;}
            Back->SetBrushFromTexture(Pictures[Index]);Back->SetRenderScale(Front->GetRenderTransform().Scale);
            Back->SetVisibility(ESlateVisibility::HitTestInvisible);
            ++Index;Elapsed=0;Front->SetBrushFromTexture(Pictures[Index]);Front->SetRenderOpacity(0);Front->SetRenderScale(FVector2D(1));
            UE_LOG(LogTemp,Display,TEXT("CatrunEpilogue picture id=%d index=%d"),Id,Index);
        }
    }
}
void UCatrunEpilogueWidget::Complete()
{
    auto* Flow=OwnerFlow.Get();
    if (!Flow || !Flow->EpiloguePlaybackFinished(Id)){Fail(TEXT("Epilogue completion no longer matches flow."));return;}
    Phase=EPhase::Complete;
    UE_LOG(LogTemp,Display,TEXT("CatrunEpilogue complete id=%d"),Id);
    if (!Flow->ReturnToMenuAfterEnding(Id))OnFailure.Broadcast(FText::FromString(TEXT("Menu return was rejected; completed picture retained.")));
}
bool UCatrunEpilogueWidget::RequestSkip()
{
    auto* Flow=OwnerFlow.Get();
    if (!Flow)return false;
    if (Phase==EPhase::Complete){Flow->ReturnToMenuAfterEnding(Id);return true;}
    if (Flow->CanSkipSelectedEnding() && Flow->SkipPreviouslySeenEnding(Id))
    {CloseMedia();Wipe->Cancel();Phase=EPhase::Complete;Flow->ReturnToMenuAfterEnding(Id);return true;}
    return false;
}
FReply UCatrunEpilogueWidget::NativeOnKeyDown(const FGeometry& Geometry,const FKeyEvent& Event)
{
    if ((Event.GetKey()==EKeys::Escape || Event.GetKey()==EKeys::SpaceBar) && RequestSkip())return FReply::Handled();
    return Super::NativeOnKeyDown(Geometry,Event);
}
void UCatrunEpilogueWidget::CloseMedia()
{
    TGuardValue<bool> Closing(bClosing,true);
    if (MediaSound)
    {
        MediaSound->SetMediaPlayer(nullptr);MediaSound->DestroyComponent();MediaSound=nullptr;
    }
    if (Player)
    {
        Player->OnMediaOpened.RemoveDynamic(this,&ThisClass::MediaOpened);Player->OnMediaOpenFailed.RemoveDynamic(this,&ThisClass::MediaFailed);
        Player->OnEndReached.RemoveDynamic(this,&ThisClass::MediaEnded);Player->OnMediaClosed.RemoveDynamic(this,&ThisClass::MediaClosed);Player->Close();
    }
    if (MediaTexture)MediaTexture->SetMediaPlayer(nullptr);
    Player=nullptr;MediaTexture=nullptr;MovieMID=nullptr;
}
void UCatrunEpilogueWidget::CancelEpilogue()
{
    auto* Flow=OwnerFlow.Get();const bool Active=Phase!=EPhase::Idle && Phase!=EPhase::Complete;
    Phase=EPhase::Idle;CloseMedia();if (Wipe)Wipe->Cancel();OwnerFlow.Reset();Pictures.Reset();
    if (Active && Flow && Flow->GetPhase()==ECatrunCinematicPhase::Epilogue)Flow->AbortEnding();
}
void UCatrunEpilogueWidget::Fail(const TCHAR* Reason)
{
    UE_LOG(LogTemp,Warning,TEXT("CatrunEpilogue failed id=%d phase=%s reason=%s"),Id,*GetPresentationPhase(),Reason);
    auto* Flow=OwnerFlow.Get();CancelEpilogue();if (Flow)Flow->AbortEnding();
    OnFailure.Broadcast(FText::FromString(Reason));
}
void UCatrunEpilogueWidget::RemoveFromParent(){CancelEpilogue();Super::RemoveFromParent();}
void UCatrunEpilogueWidget::NativeDestruct(){CancelEpilogue();Super::NativeDestruct();}
