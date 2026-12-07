# This is a sample Python script.

# Press ⌃R to execute it or replace it with your code.
# Press Double ⇧ to search everywhere for classes, files, tool windows, actions, and settings.


def print_hi(name):
    # Use a breakpoint in the code line below to debug your script.
    print(f'Hi, {name}')  # Press ⌘F8 to toggle the breakpoint.


# Press the green button in the gutter to run the script.
if __name__ == '__main__':
    print_hi('PyCharm')

# See PyCharm help at https://www.jetbrains.com/help/pycharm/


# build a slot booking system, frontend would be a webpage (dont need authorization)
# backend would be slot booking
# slot can have multiple status  Open, Held, Confirmed and canelled.
# we can mock payment dont need an implementation for this.
# for slot holding we have a 5 mins timeout within 5 mins user can book the slot and confirm or the slot goes to open state again.
# only one user shoule be able to book a single slot(so it would be a 1:1 mapping)
# and single user can have multiple booking under them
