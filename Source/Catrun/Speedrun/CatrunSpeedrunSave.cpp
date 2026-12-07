#include "Speedrun/CatrunSpeedrunSave.h"

void UCatrunSpeedrunSave::Normalize()
{
	Stages.SetNum(StageCount);
	FullRuns.RemoveAll([](const FCatrunSpeedrunFullRecord& Run) { return Run.TotalMs <= 0; });
	for (auto& Run : FullRuns) Run.SegmentMs.SetNum(StageCount);
	FullRuns.StableSort([](const auto& A, const auto& B) { return A.TotalMs < B.TotalMs; });
	if (FullRuns.Num() > MaxRecords) FullRuns.SetNum(MaxRecords);
	for (auto& Board : Stages)
	{
		Board.Records.RemoveAll([](const FCatrunSpeedrunStageRecord& Record) { return Record.Ms <= 0; });
		Board.Records.StableSort([](const auto& A, const auto& B) { return A.Ms < B.Ms; });
		if (Board.Records.Num() > MaxRecords) Board.Records.SetNum(MaxRecords);
	}
}

int32 UCatrunSpeedrunSave::InsertFull(const FCatrunSpeedrunFullRecord& Record)
{
	if (Record.TotalMs <= 0) return INDEX_NONE;
	// Ties keep the older run ahead.
	int32 Index = 0;
	while (Index < FullRuns.Num() && FullRuns[Index].TotalMs <= Record.TotalMs) ++Index;
	if (Index >= MaxRecords) return INDEX_NONE;
	FullRuns.Insert(Record, Index);
	FullRuns.Last().SegmentMs.SetNum(StageCount);
	if (FullRuns.Num() > MaxRecords) FullRuns.SetNum(MaxRecords);
	return Index;
}

int32 UCatrunSpeedrunSave::InsertStage(int32 StageIndex, const FCatrunSpeedrunStageRecord& Record)
{
	Stages.SetNum(StageCount);
	if (!Stages.IsValidIndex(StageIndex) || Record.Ms <= 0) return INDEX_NONE;
	auto& Records = Stages[StageIndex].Records;
	int32 Index = 0;
	while (Index < Records.Num() && Records[Index].Ms <= Record.Ms) ++Index;
	if (Index >= MaxRecords) return INDEX_NONE;
	Records.Insert(Record, Index);
	if (Records.Num() > MaxRecords) Records.SetNum(MaxRecords);
	return Index;
}

int32 UCatrunSpeedrunSave::GetBestStageMs(int32 StageIndex) const
{
	return Stages.IsValidIndex(StageIndex) && Stages[StageIndex].Records.Num() ? Stages[StageIndex].Records[0].Ms : -1;
}
