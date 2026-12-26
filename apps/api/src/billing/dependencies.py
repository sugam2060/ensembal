from typing import Annotated

from fastapi import Depends

from billing.service import CreditService

CreditServiceDep = Annotated[CreditService, Depends(CreditService)]
