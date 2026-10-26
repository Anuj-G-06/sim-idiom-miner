from zope.interface import Interface, Attribute, implementer

class IEmployee(Interface):

    name = Attribute("Name of employee")

    def do(work):
        """Do some work"""

@implementer(IEmployee)
class Employee:

    name = 'Anonymous'

    def do(self, work):
        return work.start()
