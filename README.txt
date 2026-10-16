Need to install the access database driver. File is found in this directory

Open the VSCode workspace. Then run the below.

```
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python.exe -m pip install --upgrade pip
pip install matplotlib pyodbc
python .\main.py
```

Then should be good to go. It is very cludgey and has a bunch of bugs but does work.

If you want the Wance database files to work and not have to maunally enter parameters then they need to be pulled of the PCs running the machines and put into `.\Wance DB Files\`. Named `Wance5kN.mdb` or `Wance1000kN.mdb` respectively. If the test number selected isn't found in that results file then you will be asked to manually enter parameters.