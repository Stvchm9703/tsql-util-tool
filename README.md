# TSql Util Tool

## Abstract 
- to backup data and DDL from Microsoft SQL (2017), and check all related object's relationship, and save as a description file, seperated by database object type (e.g. table, view table, store proc, function.), 
- to recover the data and DDL to Microsoft SQL (2017); based on the description file, to recovery the databse object recreation;
- for the description file, should record :
  - the database meta, 
  - data type (`create type`)
  - synonym (`create synonym`)
  - database table, (`create table`), 
  - view table, (`create view`)
  - index (`create index`)
  - function (`create function`)
  - procedure (`create procedure`)
- based on DDL file, to parse and generate the description file,
- based on the description file, and based on provided template to generate DBO file (no specific programming language)
- sql migration , version check, dbo object check, and strategy for field  alter / create / drop  


## Work around tool
- TSQL server 
- python related 
  - uv (python package manager)
  - ruff (python linter)
  - sqlglot (for dialect parsing and generate with template)
  - template engine (not design let, but basicaly support loop and template the parsed information)
  - ms-sql / tsql connector 
  - CSV Reader / Writer, for data backup
