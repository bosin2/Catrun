#if WITH_DEV_AUTOMATION_TESTS

#include "Misc/AutomationTest.h"
#include "Grid/CatrunGridData.h"
#include "Sound/SoundPropagation.h"
#include "HAL/PlatformTime.h"
#include "Math/RandomStream.h"
#include <cmath>
#include <limits>

namespace
{
    FCatrunGridData MakePairGrid(int32 Size, float CellSize = 25.f)
    {
        FCatrunGridData Grid;
        Grid.Width = Grid.Height = Size;
        Grid.CellSize = CellSize;
        Grid.Walkable.Init(1, Grid.NumCells());
        Grid.EdgeMask.Init(255, Grid.NumCells());
        Grid.CostMultiplier.Init(1.f, Grid.NumCells());
        return Grid;
    }

    bool SameField(const TArray<float>& A, const TArray<float>& B)
    {
        return A.Num() == B.Num() && (A.IsEmpty()
            || FMemory::Memcmp(A.GetData(), B.GetData(), A.Num() * sizeof(float)) == 0);
    }

    bool ComparePair(FAutomationTestBase& Test, const TCHAR* Label, const FCatrunGridData& Grid,
        const TArray<uint8>& Gates, int32 Source, float HearingBudget, float PictureBudget)
    {
        TArray<float> ExpectedHearing, ExpectedPicture, Hearing, Picture;
        const int32 ExpectedCount = CatrunSoundPropagation::Run(Grid, Gates, Source, HearingBudget, ExpectedHearing);
        CatrunSoundPropagation::Run(Grid, Gates, Source, PictureBudget, ExpectedPicture);
        const int32 ActualCount = CatrunSoundPropagation::RunHearingAndPicture(
            Grid, Gates, Source, HearingBudget, PictureBudget, Hearing, Picture);
        const bool bSame = ExpectedCount == ActualCount && SameField(ExpectedHearing, Hearing)
            && SameField(ExpectedPicture, Picture);
        if (!bSame)
        {
            int32 First = INDEX_NONE;
            for (int32 I = 0; I < FMath::Min(ExpectedHearing.Num(), Hearing.Num()); ++I)
                if (FMemory::Memcmp(&ExpectedHearing[I], &Hearing[I], sizeof(float)) != 0) { First = I; break; }
            Test.AddError(FString::Printf(TEXT("%s: H=%g P=%g source=%d counts %d/%d first hearing mismatch=%d expected=%g actual=%g"),
                Label, HearingBudget, PictureBudget, Source, ExpectedCount, ActualCount, First,
                ExpectedHearing.IsValidIndex(First) ? ExpectedHearing[First] : -1.f,
                Hearing.IsValidIndex(First) ? Hearing[First] : -1.f));
        }
        return bSame;
    }

    bool CompareBoundary(FAutomationTestBase& Test, const TCHAR* Label, const FCatrunGridData& Grid,
        const TArray<uint8>& Gates, int32 Source, int32 BoundaryCell, float ReferenceBudget)
    {
        TArray<float> Reference;
        CatrunSoundPropagation::Run(Grid, Gates, Source, ReferenceBudget, Reference);
        if (!Reference.IsValidIndex(BoundaryCell) || Reference[BoundaryCell] == CatrunSoundPropagation::Unreached
            || !FMath::IsFinite(Reference[BoundaryCell]) || Reference[BoundaryCell] <= 0.f)
        {
            Test.AddError(FString::Printf(TEXT("%s: boundary fixture did not reach the requested positive-distance cell"), Label));
            return false;
        }
        const float Boundary = Reference[BoundaryCell];
        const float Infinity = std::numeric_limits<float>::infinity();
        for (float Hearing : { std::nextafterf(Boundary, -Infinity), Boundary, std::nextafterf(Boundary, Infinity) })
        {
            // Keep H < P even when adding two ordinary cells would round back to H.
            const float Picture = Hearing + FMath::Max(Grid.CellSize * 2.f, Hearing * .25f);
            if (!(Picture > Hearing) || !FMath::IsFinite(Picture))
            {
                Test.AddError(FString::Printf(TEXT("%s: boundary fixture needs distinct finite budgets"), Label));
                return false;
            }
            if (!ComparePair(Test, Label, Grid, Gates, Source, Hearing, Picture)) return false;
        }
        return true;
    }

    bool CompareInputAlias(FAutomationTestBase& Test, bool bAliasCost, bool bAliasHearing)
    {
        auto ExpectedGrid = MakePairGrid(7);
        ExpectedGrid.PuzzleClearance.Init(100.f, ExpectedGrid.NumCells());
        ExpectedGrid.CostMultiplier[ExpectedGrid.CellIndex(4, 3)] = 2.f;
        auto ActualGrid = ExpectedGrid; // Deep-copy both input arrays before either oracle runs.
        TArray<uint8> Gates;
        TArray<float> ExpectedOther, ActualOther;
        auto& ExpectedInput = bAliasCost ? ExpectedGrid.CostMultiplier : ExpectedGrid.PuzzleClearance;
        auto& ActualInput = bAliasCost ? ActualGrid.CostMultiplier : ActualGrid.PuzzleClearance;
        auto& ExpectedHearing = bAliasHearing ? ExpectedInput : ExpectedOther;
        auto& ExpectedPicture = bAliasHearing ? ExpectedOther : ExpectedInput;
        auto& ActualHearing = bAliasHearing ? ActualInput : ActualOther;
        auto& ActualPicture = bAliasHearing ? ActualOther : ActualInput;
        const int32 Source = ExpectedGrid.CellIndex(3, 3);
        const int32 ExpectedCount = CatrunSoundPropagation::Run(ExpectedGrid, Gates, Source, 50.f, ExpectedHearing);
        CatrunSoundPropagation::Run(ExpectedGrid, Gates, Source, 100.f, ExpectedPicture);
        const int32 ActualCount = CatrunSoundPropagation::RunHearingAndPicture(
            ActualGrid, Gates, Source, 50.f, 100.f, ActualHearing, ActualPicture);
        const bool bSame = ExpectedCount == ActualCount && SameField(ExpectedHearing, ActualHearing)
            && SameField(ExpectedPicture, ActualPicture)
            && SameField(ExpectedGrid.CostMultiplier, ActualGrid.CostMultiplier)
            && SameField(ExpectedGrid.PuzzleClearance, ActualGrid.PuzzleClearance);
        if (!bSame)
            Test.AddError(FString::Printf(TEXT("%s aliases Grid.%s: sequential output/count/mutated-input mismatch"),
                bAliasHearing ? TEXT("Hearing") : TEXT("Picture"),
                bAliasCost ? TEXT("CostMultiplier") : TEXT("PuzzleClearance")));
        return bSame;
    }

    void CloseEdge(FCatrunGridData& Grid, int32 Cell, int32 Dir)
    {
        const int32 Other = Grid.Neighbor(Cell, Dir);
        Grid.EdgeMask[Cell] &= ~(1 << Dir);
        if (Other != INDEX_NONE) Grid.EdgeMask[Other] &= ~(1 << CatrunGrid::Opposite[Dir]);
    }
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSoundPairDifferentialTest,
    "Catrun.Sound.Propagation.PairedBudgetsMatchIndependentRuns",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FSoundPairDifferentialTest::RunTest(const FString&)
{
    int32 Cases = 0;
    int64 Cells = 0;
    // Each oracle uses the unchanged Run twice, including its own heap/accepted array.
    // Compare both fields bitwise across every cell, not only cells reached by hearing.
    for (int32 Seed = 0; Seed < 32; ++Seed)
    {
        FRandomStream Random(0x51A70 + Seed);
        auto Grid = MakePairGrid(9 + 4 * (Seed % 3), Seed % 4 == 0 ? 5.f : 25.f);
        TArray<uint8> Gates;
        Gates.Init(0, Grid.NumCells());
        Grid.PuzzleClearance.Init(Grid.CellSize * 4.f, Grid.NumCells());
        constexpr float Costs[] = { .25f, .5f, 1.f, 1.25f, 2.f, 4.f };
        for (int32 Cell = 0; Cell < Grid.NumCells(); ++Cell)
        {
            Grid.CostMultiplier[Cell] = Costs[Random.RandRange(0, 5)];
            if (Seed % 8 != 0)
            {
                if (Random.FRand() < .06f) Grid.Walkable[Cell] = 0;
                if (Random.FRand() < .04f) Gates[Cell] = 1;
                if (Random.FRand() < .03f) Grid.PuzzleClearance[Cell] = Grid.CellSize * .5f;
                if (Random.FRand() < .18f) CloseEdge(Grid, Cell, Random.RandRange(0, 7));
            }
        }
        const int32 Source = Grid.CellIndex(Grid.Width / 2, Grid.Height / 2);
        Grid.Walkable[Source] = 1;
        Grid.PuzzleClearance[Source] = Grid.CellSize * 4.f;
        Gates[Source] = 0;
        TArray<float> Reference;
        CatrunSoundPropagation::Run(Grid, Gates, Source, 2000.f, Reference);
        TArray<float> Budgets = { 0.f, -0.f, Grid.CellSize, 190.f, 250.f, 500.f };
        // Exact, just-before and just-after an actually computed boundary.
        for (const float Distance : Reference)
        {
            if (Distance > Grid.CellSize && Distance < 500.f)
            {
                Budgets.Add(std::nextafterf(Distance, -std::numeric_limits<float>::infinity()));
                Budgets.Add(Distance);
                Budgets.Add(std::nextafterf(Distance, std::numeric_limits<float>::infinity()));
                break;
            }
        }
        for (float Hearing : Budgets)
        {
            const FString Label = FString::Printf(TEXT("seed=%d"), Seed);
            if (!ComparePair(*this, *Label, Grid, Gates, Source, Hearing, Hearing + Grid.CellSize * 2.f)) return false;
            ++Cases;
            Cells += Grid.NumCells();
        }
        if (!ComparePair(*this, TEXT("equal budgets"), Grid, Gates, Source, 250.f, 250.f)) return false;
        Cells += Grid.NumCells();
    }
    AddInfo(FString::Printf(TEXT("Paired-field differential cases=%d, hearing+picture cells compared=%lld"), Cases + 32, Cells * 2));
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSoundPairExceptionalAndSnapshotTest,
    "Catrun.Sound.Propagation.PairedBudgetsPreserveExceptionalInputsAndSnapshots",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FSoundPairExceptionalAndSnapshotTest::RunTest(const FString&)
{
    const float NaN = std::numeric_limits<float>::quiet_NaN();
    const float Infinity = std::numeric_limits<float>::infinity();
    const float Huge = std::numeric_limits<float>::max();
    TArray<uint8> Gates;
    auto Grid = MakePairGrid(11);
    const int32 Source = Grid.CellIndex(2, 5);
    const float BudgetPairs[][2] = { {0.f,50.f}, {-1.f,49.f}, {NaN,NaN}, {Infinity,Infinity},
        {500.f,NaN}, {500.f,Infinity}, {250.f,190.f}, {Huge,Huge}, {Huge,Infinity} };
    for (const auto& Pair : BudgetPairs)
        if (!ComparePair(*this, TEXT("budget edge"), Grid, Gates, Source, Pair[0], Pair[1])) return false;
    for (float Size : { 0.f, -1.f, 1.f, std::numeric_limits<float>::denorm_min(), Huge, Infinity, NaN })
    {
        Grid.CellSize = Size;
        if (!ComparePair(*this, TEXT("cell-size fallback"), Grid, Gates, Source, 250.f, 300.f)) return false;
    }
    Grid = MakePairGrid(11);
    const int32 BadSources[] = { INDEX_NONE, Grid.NumCells(), MAX_int32 };
    for (int32 BadSource : BadSources)
        if (!ComparePair(*this, TEXT("invalid source"), Grid, Gates, BadSource, 250.f, 300.f)) return false;
    Grid.Walkable[Source] = 0;
    if (!ComparePair(*this, TEXT("blocked source"), Grid, Gates, Source, 250.f, 300.f)) return false;
    Grid.Walkable[Source] = 1;
    for (int32 I = 0; I < 6; ++I)
        Grid.CostMultiplier[I] = (I == 0 ? 0.f : I == 1 ? -1.f : I == 2 ? NaN : I == 3 ? Infinity : I == 4 ? Huge : std::numeric_limits<float>::denorm_min());
    if (!ComparePair(*this, TEXT("exceptional costs"), Grid, Gates, Source, Huge, Huge)) return false;

    // These fixtures use H < P: equal budgets alone cannot expose prefix-order errors.
    // The native oracle intentionally observes the engine's actual denormal/FTZ mode.
    auto TinyGrid = MakePairGrid(7);
    TinyGrid.CostMultiplier[TinyGrid.CellIndex(3, 3)] = std::numeric_limits<float>::denorm_min();
    TinyGrid.CostMultiplier[TinyGrid.CellIndex(4, 3)] = std::numeric_limits<float>::denorm_min();
    const int32 TinySource = TinyGrid.CellIndex(2, 3);
    if (!ComparePair(*this, TEXT("adjacent denormal costs"), TinyGrid, Gates, TinySource, 12.5f, 62.5f)) return false;
    // This ordinary-cost boundary remains reachable if the engine flushes denormals to zero.
    if (!CompareBoundary(*this, TEXT("denormal-neighbor boundary"), TinyGrid, Gates, TinySource,
        TinyGrid.CellIndex(1, 3), 200.f)) return false;

    auto LargeGrid = MakePairGrid(7);
    const int32 LargeSource = LargeGrid.CellIndex(3, 3);
    LargeGrid.CostMultiplier[LargeSource] = 1.e20f;
    LargeGrid.CostMultiplier[LargeGrid.CellIndex(4, 3)] = 1.e20f;
    if (!ComparePair(*this, TEXT("adjacent large finite costs"), LargeGrid, Gates, LargeSource, 1.25e21f, 4.e21f)) return false;
    if (!CompareBoundary(*this, TEXT("large finite boundary"), LargeGrid, Gates, LargeSource,
        LargeGrid.CellIndex(4, 3), 4.e21f)) return false;

    auto OverflowGrid = MakePairGrid(7);
    const int32 OverflowSource = OverflowGrid.CellIndex(3, 3);
    OverflowGrid.CostMultiplier[OverflowSource] = Huge * .75f;
    OverflowGrid.CostMultiplier[OverflowGrid.CellIndex(4, 3)] = Huge * .75f;
    if (!ComparePair(*this, TEXT("adjacent finite-cost sum overflow"), OverflowGrid, Gates, OverflowSource,
        Huge * .25f, Huge * .5f)) return false;
    // A source inside the extreme pair exercises the overflowing sum but cannot spread.
    // Also keep the same pair in a nontrivial normal frontier with distinct H/P prefixes.
    const int32 OverflowFrontierSource = OverflowGrid.CellIndex(1, 3);
    if (!ComparePair(*this, TEXT("sum-overflow pair beside normal frontier"), OverflowGrid, Gates,
        OverflowFrontierSource, 25.f, 100.f)) return false;
    if (!CompareBoundary(*this, TEXT("sum-overflow-neighbor boundary"), OverflowGrid, Gates,
        OverflowFrontierSource, OverflowGrid.CellIndex(2, 3), 200.f)) return false;

    auto NaNWallGrid = MakePairGrid(7);
    for (int32 Y = 0; Y < NaNWallGrid.Height; ++Y)
        NaNWallGrid.CostMultiplier[NaNWallGrid.CellIndex(3, Y)] = NaN;
    const int32 WallSource = NaNWallGrid.CellIndex(1, 3);
    if (!ComparePair(*this, TEXT("NaN cost wall"), NaNWallGrid, Gates, WallSource, 25.f, 100.f)) return false;
    if (!CompareBoundary(*this, TEXT("NaN-wall boundary"), NaNWallGrid, Gates, WallSource,
        NaNWallGrid.CellIndex(2, 3), 200.f)) return false;

    const auto SymmetricGrid = MakePairGrid(9);
    const int32 SymmetricSource = SymmetricGrid.CellIndex(4, 4);
    for (int32 Offset = 1; Offset <= 3; ++Offset)
    {
        if (!CompareBoundary(*this, TEXT("uniform symmetric axial heap ties"), SymmetricGrid, Gates, SymmetricSource,
            SymmetricGrid.CellIndex(4 + Offset, 4), 500.f)) return false;
        if (!CompareBoundary(*this, TEXT("uniform symmetric diagonal heap ties"), SymmetricGrid, Gates, SymmetricSource,
            SymmetricGrid.CellIndex(4 + Offset, 4 + Offset), 500.f)) return false;
    }

    // Array validity and short gate arrays retain Run's existing contract.
    Gates.Init(1, 3);
    if (!ComparePair(*this, TEXT("short gates"), Grid, Gates, Source, 250.f, 300.f)) return false;
    Grid.CostMultiplier.Pop();
    if (!ComparePair(*this, TEXT("malformed cost array"), Grid, Gates, Source, 250.f, 300.f)) return false;
    Grid = MakePairGrid(0);
    if (!ComparePair(*this, TEXT("empty grid"), Grid, Gates, 0, 250.f, 300.f)) return false;

    Grid = MakePairGrid(11);
    Gates.Init(0, Grid.NumCells());
    for (int32 Y = 0; Y < Grid.Height; ++Y)
        if (Y != 5) CloseEdge(Grid, Grid.CellIndex(5, Y), CatrunGrid::DirE);
    for (int32 Snapshot = 0; Snapshot < 4; ++Snapshot)
    {
        if (Snapshot == 1) Gates[Grid.CellIndex(6, 5)] = 1;
        if (Snapshot == 2) { Gates[Grid.CellIndex(6, 5)] = 0; Grid.CostMultiplier[Grid.CellIndex(6, 5)] = 4.f; }
        if (Snapshot == 3) { Grid.CostMultiplier[Grid.CellIndex(6, 5)] = 1.f; Grid.PuzzleClearance.Init(100.f, Grid.NumCells()); Grid.PuzzleClearance[Grid.CellIndex(6, 5)] = 0.f; }
        if (!ComparePair(*this, TEXT("fresh door/statue snapshot"), Grid, Gates, Source, 250.f, 300.f)) return false;
    }
    // Aliasing follows the original sequential pair: final array is the picture, count is hearing.
    TArray<float> AliasExpected, AliasActual;
    const int32 ExpectedCount = CatrunSoundPropagation::Run(Grid, Gates, Source, 250.f, AliasExpected);
    CatrunSoundPropagation::Run(Grid, Gates, Source, 300.f, AliasExpected);
    const int32 Count = CatrunSoundPropagation::RunHearingAndPicture(Grid, Gates, Source, 250.f, 300.f, AliasActual, AliasActual);
    TestEqual(TEXT("Aliased outputs preserve hearing count"), Count, ExpectedCount);
    TestTrue(TEXT("Aliased outputs preserve final picture"), SameField(AliasExpected, AliasActual));
    // Both float input arrays can alias either output. Compare independent grid copies,
    // both output fields, hearing count, and both mutated input arrays after the pair.
    for (bool bAliasCost : { false, true })
        for (bool bAliasHearing : { false, true })
            if (!CompareInputAlias(*this, bAliasCost, bAliasHearing)) return false;
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSoundPairBenchmarkTest,
    "Catrun.Sound.Propagation.PairedBudgetMicrobenchmark",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FSoundPairBenchmarkTest::RunTest(const FString&)
{
    auto Grid = MakePairGrid(41);
    TArray<uint8> Gates;
    Gates.Init(0, Grid.NumCells());
    for (int32 Y = 0; Y < Grid.Height; ++Y)
        for (int32 X = 0; X < Grid.Width; ++X)
        {
            const int32 Cell = Grid.CellIndex(X, Y);
            Grid.CostMultiplier[Cell] = (X / 7 + Y / 5) % 3 == 0 ? 2.f : 1.f;
            if (X == 24 && Y != 18 && Y != 28) CloseEdge(Grid, Cell, CatrunGrid::DirE);
        }
    const int32 Source = Grid.CellIndex(20, 20);
    TArray<float> Hearing, Picture;
    auto Baseline = [&]() { const int32 Reached = CatrunSoundPropagation::Run(Grid, Gates, Source, 500.f, Hearing);
        CatrunSoundPropagation::Run(Grid, Gates, Source, 550.f, Picture); return Reached; };
    auto Candidate = [&]() { return CatrunSoundPropagation::RunHearingAndPicture(Grid, Gates, Source, 500.f, 550.f, Hearing, Picture); };
    const int32 ExpectedCount = Baseline();
    const auto ExpectedHearing = Hearing, ExpectedPicture = Picture;
    Candidate(); Baseline(); Candidate(); // warm code/allocator caches
    TArray<double> BaselineMs, CandidateMs;
    constexpr int32 Repeats = 12;
    auto TimeBatch = [&](bool bCandidate)
    {
        const double Start = FPlatformTime::Seconds();
        int32 TotalReached = 0;
        for (int32 I = 0; I < Repeats; ++I) TotalReached += bCandidate ? Candidate() : Baseline();
        const double Elapsed = (FPlatformTime::Seconds() - Start) * 1000. / Repeats;
        TestEqual(TEXT("Timed calls retain reached cells"), TotalReached, ExpectedCount * Repeats);
        TestTrue(TEXT("Timed calls retain bitwise hearing field"), SameField(Hearing, ExpectedHearing));
        TestTrue(TEXT("Timed calls retain bitwise picture field"), SameField(Picture, ExpectedPicture));
        return Elapsed;
    };
    for (int32 Round = 0; Round < 5; ++Round)
    {
        if (Round % 2 == 0) { BaselineMs.Add(TimeBatch(false)); CandidateMs.Add(TimeBatch(true)); }
        else { CandidateMs.Add(TimeBatch(true)); BaselineMs.Add(TimeBatch(false)); }
    }
    BaselineMs.Sort(); CandidateMs.Sort();
    AddInfo(FString::Printf(TEXT("Paired budget microbenchmark: 41x41 mixed-cost wall grid, H=500 P=550, %d repeats x5 alternating rounds. Median ms/emission old=%0.6f paired=%0.6f ratio=%0.3f; observational CPU-only, no FPS assertion."),
        Repeats, BaselineMs[2], CandidateMs[2], BaselineMs[2] > 0. ? CandidateMs[2] / BaselineMs[2] : 0.));
    return true;
}

#endif
