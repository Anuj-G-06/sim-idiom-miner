class Resource:
    ...
    def close(self) -> None:
        self.file.close()
        self.lock.release()
