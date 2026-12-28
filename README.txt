RAMPURIA ELECTRICITY BILLING - first version

SETTING UP (once)
1. Install Python 3 from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
2. Unzip this folder to D:\ (not inside a zip, not on a shared drive).
3. Double-click "Start Billing.bat". The app opens in your browser.

EVERY MONTH
1. Dashboard > Tenant Electricity Bills > Start <month>.
2. Print the Reading sheet.
3. Staff enter the CESC bill figures and readings, then Save.
4. Vinod checks the Bills page and approves with his PIN (the first approval sets it).
5. Print all reimbursement bills and the statement. Sign, and scan those sent by email.

DASHBOARD
Five blocks: Rent, Service Charges, Generator, CESC Bills, Tenant Electricity Bills. Point at a month, or click
it, for details, actions and reports. Contracted load with CESC is in kW.
Drafts are opened by the app when due, never approved or sent: rent and service from the 25th of the month
before, generator from the 25th of the month, electricity from the 1st. The previous month must be approved.
CESC's own bills: the PDF button opens the file from your CESC folder (set under Settings). If the file name
does not show the month, choose the file once. history.json must stay beside app.py.

RENT, SERVICE AND GENERATOR (on the Dashboard, or menu: Rent & Generator)
Start the month, check the amounts, approve with PIN, Send to Tally.
Generate e-invoices and print from Tally. Rent increases: Charges and increases > Edit.

CREDIT NOTES: menu "Credit notes" > choose company and year > Check credit notes. Confirm which bill
each one reverses. Missing replacement bills can be ticked and added. Tally is only read.

NOT YET INCLUDED: email, Power BI files.
Until then keep running the Excel workbook and compare the figures.

YOUR DATA is in the "data" folder; dated copies are in data\backups.
Copy that folder to another drive now and then. Do not delete it when updating the app.

PREMISES LEFT BY A TENANT
A tenant marked Left is not listed for a month in which no units were used and no bill was issued.
His sub-meter stays on the reading sheet as "vacant premises" and needs a reading each month. Units used
there are not billed; Analysis shows them at CESC's average rate, marked as estimated, as the company's cost.
When the space is let again or the meter removed, edit the old tenant and tick "stop reading this meter".
