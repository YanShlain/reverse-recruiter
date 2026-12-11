I have a several requirements:

1. Remove columns "company size" and "salary"
2. Add filter to each column
3. All values in the Growth column > 20% mark with light green background and bold dark green font.
4. All values in the Score column > 70% mark with light green background and bold dark green font. And less than 50 mark with a light red background. 
5. Add "X" button in the company column, if this button is clicked this company should be stored in the excluded company table in the RDBMS 
6. Add "X" button in the Position column. If this button is click store this company and the Position to the dedicated table in the RDBMS
7. Store each retrieved job in my searches in the dedicated table in the RDBMS with Company, Position description and Position Id. When position id is a primary key. Lets name this table as positions. And create one more table let call it applications with Position Id, Company, Position name, Status and Date when the status is changed. The row keys is the Position Id and status.
8. Remove saved searches button as in the attached image. Just save the most recently used search when user click on Search button


Is it clear? Do you have a questions?

![attached image](brief-image-1.png)
