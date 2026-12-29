Title: Exercise sheet: unit tests
Lesson: 4
Kind: exercise sheet
Author: the course teacher (synthetic, written for the prototype)
Licence: CC BY 4.0
Agent use: allowed

The function below returns the price of a cinema ticket.

    def ticket_price(age, is_student):
        if age < 0:
            raise ValueError("age cannot be negative")
        if age < 12:
            return 5
        if is_student or age >= 65:
            return 7
        return 10

Exercise 1. Write one unit test for each branch of the function.

Exercise 2. Which ages are the edge cases? Write tests for ages 11, 12, 64 and 65.

Exercise 3. Write a test that checks a negative age raises an error.

Exercise 4. A colleague says "the function is tested, coverage is 100%". Give one reason why this does not
prove the function is correct.
