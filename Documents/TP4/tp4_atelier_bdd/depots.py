
"""Le patron Dépôt : une seule interface, deux façons de stocker."""
from abc import ABC, abstractmethod

from sqlalchemy import and_, create_engine, func, or_, select
from sqlalchemy.orm import Session

import base
from exceptions import MachineInconnue
from modeles import Base, Machine, Releve


class Depot(ABC):
    """Interface commune aux deux dépôts."""

    @abstractmethod
    def ajouter_machines(self, machines: dict[str, dict]) -> None:
        pass

    @abstractmethod
    def importer_releves(self, releves: list) -> int:
        pass

    @abstractmethod
    def moyennes(self) -> dict[str, tuple[float, float]]:
        pass

    @abstractmethod
    def alertes(self) -> list[tuple[str, str]]:
        pass

    @abstractmethod
    def releves_de(self, machine_id: str) -> list[tuple[str, float, float]]:
        pass

    @abstractmethod
    def classement(self) -> list[tuple[str, int]]:
        pass

    @abstractmethod
    def fermer(self) -> None:
        pass

    def __enter__(self):
        return self

    def __exit__(self, *erreur):
        self.fermer()


# --- Étape 5 : dépôt SQLAlchemy ---
class DepotORM(Depot):

    def __init__(self, url: str = "sqlite://"):
        self.moteur = create_engine(url)
        Base.metadata.create_all(self.moteur)

    def fermer(self):
        self.moteur.dispose()

    def ajouter_machines(self, machines):
        with Session(self.moteur) as session:
            objets = [
                Machine(**fiche)
                for fiche in machines.values()
            ]
            session.add_all(objets)
            session.commit()

    def importer_releves(self, releves):
        with Session(self.moteur) as session:
            objets = [
                Releve(
                    machine_id=machine_id,
                    horodatage=horodatage.strftime(base.FORMAT_DATE),
                    temperature=temperature,
                    vibration=vibration,
                )
                for machine_id, horodatage, temperature, vibration in releves
            ]
            session.add_all(objets)
            session.commit()
            return len(objets)

    def moyennes(self):
        with Session(self.moteur) as session:
            resultat = session.execute(
                select(
                    Releve.machine_id,
                    func.round(func.avg(Releve.temperature), 1),
                    func.round(func.avg(Releve.vibration), 2),
                )
                .group_by(Releve.machine_id)
                .order_by(Releve.machine_id)
            ).all()

            return {
                machine_id: (temperature, vibration)
                for machine_id, temperature, vibration in resultat
            }

    def alertes(self):
        with Session(self.moteur) as session:
            condition = or_(
                Releve.temperature > Machine.temp_max,
                Releve.vibration > Machine.vib_max,
            )

            resultat = session.execute(
                select(Machine.id, Releve.horodatage)
                .join(Releve)
                .where(condition)
                .order_by(Releve.horodatage, Machine.id)
            ).all()

            return [
                (machine_id, horodatage)
                for machine_id, horodatage in resultat
            ]

    def releves_de(self, machine_id):
        with Session(self.moteur) as session:
            machine = session.get(Machine, machine_id)

            if machine is None:
                raise MachineInconnue(machine_id)

            return [
                (r.horodatage, r.temperature, r.vibration)
                for r in machine.releves
            ]

    # --- Étape 7
    def classement(self):
        with Session(self.moteur) as session:
            condition = and_(
                Releve.machine_id == Machine.id,
                or_(
                    Releve.temperature > Machine.temp_max,
                    Releve.vibration > Machine.vib_max,
                ),
            )

            resultat = session.execute(
                select(Machine.id, func.count(Releve.id))
                .outerjoin(Releve, condition)
                .group_by(Machine.id)
                .order_by(func.count(Releve.id).desc(), Machine.id)
            ).all()

            return [
                (machine_id, nombre)
                for machine_id, nombre in resultat
            ]


# --- Étape 6 : dépôt sqlite3 ---
class DepotSQL(Depot):

    def __init__(self, chemin=":memory:"):
        self.conn = base.connecter(chemin)
        base.creer_schema(self.conn)

    def fermer(self):
        self.conn.close()

    def ajouter_machines(self, machines):
        for fiche in machines.values():
            base.ajouter_machine(self.conn, fiche)

    def importer_releves(self, releves):
        return base.ajouter_releves(self.conn, releves)

    def moyennes(self):
        return base.moyennes(self.conn)

    def alertes(self):
        return base.alertes(self.conn)

    def releves_de(self, machine_id):
        machine = base.chercher_machine(self.conn, machine_id)

        if machine is None:
            raise MachineInconnue(machine_id)

        return base.releves_de(self.conn, machine_id)
    # --- Étape 7
    def classement(self):
        return base.classement(self.conn)



def rapport(depot: Depot) -> str:
    lignes = ["Moyennes par machine :"]

    for machine, (temp, vib) in depot.moyennes().items():
        lignes.append(
            f"  {machine}  température {temp:5.1f}   vibration {vib:4.2f}"
        )

    alertes = depot.alertes()
    lignes.append(f"Relevés en alerte : {len(alertes)}")

    for machine, horodatage in alertes:
        lignes.append(f"  {horodatage}  {machine}")

    return "\n".join(lignes)
