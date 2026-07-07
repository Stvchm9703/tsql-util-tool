based on current project and following requirement, fix the code : 
1. the `diff` command is a bit wierd, let's say I am try to run the following command 
```bash
# snapshot from Dev DB
# set to dev db 
SET MSSQL_DATABASE=EPOS_DEV
# run the snapshot 
uv run tsql-util backup -o samples/EPOS_DEV__260630_1808 --db-name=EPOS_DEV

# snapshot from SIT DB
# set to sit db 
SET MSSQL_DATABASE=EPOS_SIT
# run the snapshot 
uv run tsql-util backup -o samples/EPOS_SIT__260630_1808 --db-name=EPOS_SIT

# create a instance migrate diff 

uv run tsql-util diff samples/EPOS_DEV__260630_1808 samples/EPOS_SIT__260630_1808 -o ./samples_diff/mig__260630_1808.sql
```
  however, 
  1. in the `backup`, the `type` dbo are not exported;
  2. in the `diff`, the `table` alter column may igone constraints the similar pattern like : "PK__CashAdju__3214EC0712EA803B" , the pattern like "(PK|FK)__(constraint_name)__(hash-like)"
  3. in the `diff`, the `view` view table should use `alter view` to change the view content;
  4. in the `diff`, the `type` tvp type should use `drop type` and `create type` to change the TVP type;
  5. since the tvp type changin may case error for update by the store-proc or function, so you may need to add the extra process to priority the handle `type` and `proc` modifity process :
     - if `type` have change, 
      - step-1. create a type alias, 
      - step-2. alter the related store-proc with new type alias, 
      - step-3. drop the old type, 
      - step-4. create the new type with original type name, 
      - step-5. alter the related store-proc with original type,
  6. in the `migrate`'s config, may also consider the data sync of system parameter / user configuration data syncing; (may create plan for that)
