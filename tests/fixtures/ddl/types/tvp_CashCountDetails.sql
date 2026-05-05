create type tvp_CashCountDetails as table
    (
    DeviceId int not null,
    CenterCode nvarchar(10) not null,
    CashCountId int not null,
    Denomination numeric (28, 12) not null,
    Quantity int not null,
    CreatedOn datetime not null,
    CreatedBy nvarchar(50) not null,
    ModifiedOn datetime,
    ModifiedBy nvarchar(50),
    RecordStatus char not null
    )
    go
