class Circle(Shape):
    def set_radius(self, radius: float) -> Self:
        self.radius = radius
        return self
