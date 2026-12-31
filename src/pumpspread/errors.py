class PumpSpreadError(Exception):
    pass


class SourceListError(PumpSpreadError):
    pass


class SourceUnavailable(PumpSpreadError):
    pass


class RefusedFile(PumpSpreadError):
    pass


class UnsafeAddress(RefusedFile):
    pass


class AnotherRun(PumpSpreadError):
    pass


class NotEnoughSpace(PumpSpreadError):
    pass


class StoreDamaged(PumpSpreadError):
    pass


class BuildFailed(PumpSpreadError):
    pass


class HistoryDamaged(PumpSpreadError):
    pass


class UpdateFailed(PumpSpreadError):
    pass


class CloudRefused(PumpSpreadError):
    pass
